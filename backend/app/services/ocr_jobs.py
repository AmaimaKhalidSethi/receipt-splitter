"""Asynchronous OCR jobs for the poll-based flow (ADR 001).

* One worker thread: OCR concurrency is exactly 1 (0.1 CPU host).
* Bounded queue: a global and a per-user pending cap, so one user cannot starve others and the
  server cannot be asked to hold an unbounded backlog of decoded images in memory.
* Jobs live in memory only (images and drafts are never persisted) and expire after a TTL.
  A restart loses in-flight jobs; the client simply re-uploads.
"""

import logging
import threading
import time
import uuid
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Literal

from PIL import Image

from app.services.ocr.base import OCREngine, OCRTimeoutError, OCRUnavailableError
from app.services.ocr.pipeline import PipelineResult, run_pipeline

log = logging.getLogger("app.ocr_jobs")
Status = Literal["queued", "processing", "done", "failed"]


class TooBusyError(Exception):
    def __init__(self, scope: str) -> None:
        super().__init__(scope)
        self.scope = scope


@dataclass
class Job:
    id: uuid.UUID
    user_id: uuid.UUID
    created_at: float
    status: Status = "queued"
    image: Image.Image | None = field(default=None, repr=False)
    result: PipelineResult | None = None
    error_code: str | None = None


class OcrJobService:
    MAX_STORED = 200

    def __init__(
        self,
        engine: OCREngine,
        *,
        timeout_s: float = 45.0,
        max_pending_global: int = 4,
        max_pending_per_user: int = 2,
        ttl_s: int = 900,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._engine, self._timeout = engine, timeout_s
        self._max_global, self._max_user, self._ttl = (
            max_pending_global,
            max_pending_per_user,
            ttl_s,
        )
        self._clock = clock
        self._jobs: dict[uuid.UUID, Job] = {}
        self._lock = threading.Lock()
        self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="ocr")

    def submit(self, user_id: uuid.UUID, image: Image.Image) -> Job:
        with self._lock:
            self._purge()
            pending = [j for j in self._jobs.values() if j.status in {"queued", "processing"}]
            if len(pending) >= self._max_global:
                raise TooBusyError("global")
            if sum(1 for j in pending if j.user_id == user_id) >= self._max_user:
                raise TooBusyError("user")
            # Grayscale is all OCR needs and is a third of the memory of RGB while jobs wait.
            job = Job(
                id=uuid.uuid4(), user_id=user_id, created_at=self._clock(), image=image.convert("L")
            )
            self._jobs[job.id] = job
        self._pool.submit(self._run, job.id)
        return job

    def get(self, user_id: uuid.UUID, job_id: uuid.UUID) -> Job | None:
        """Owner-checked lookup: another user's job is indistinguishable from a missing one."""
        with self._lock:
            self._purge()
            job = self._jobs.get(job_id)
            return job if job is not None and job.user_id == user_id else None

    def shutdown(self) -> None:
        self._pool.shutdown(wait=False, cancel_futures=True)

    def _purge(self) -> None:
        now = self._clock()
        expired = [
            i
            for i, j in self._jobs.items()
            if now - j.created_at > self._ttl and j.status in {"done", "failed"}
        ]
        for i in expired:
            del self._jobs[i]
        while len(self._jobs) > self.MAX_STORED:  # hard cap: drop oldest finished jobs first
            finished = sorted(
                (j for j in self._jobs.values() if j.status in {"done", "failed"}),
                key=lambda j: j.created_at,
            )
            if not finished:
                break
            del self._jobs[finished[0].id]

    def _run(self, job_id: uuid.UUID) -> None:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None or job.image is None:
                return
            job.status = "processing"
            image = job.image
        try:
            result = run_pipeline(image, self._engine, timeout_s=self._timeout)
            outcome: tuple[Status, PipelineResult | None, str | None] = ("done", result, None)
        except OCRTimeoutError:
            outcome = ("failed", None, "ocr_timeout")
        except OCRUnavailableError:
            log.error("OCR engine unavailable")
            outcome = ("failed", None, "ocr_unavailable")
        except Exception:  # noqa: BLE001 - never let a worker die; details go to logs, not to users
            log.exception("OCR job failed")
            outcome = ("failed", None, "ocr_failed")
        with self._lock:
            job.status, job.result, job.error_code = outcome
            job.image = None  # free the decoded image immediately
