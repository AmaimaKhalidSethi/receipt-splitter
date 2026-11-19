import threading
import time
import uuid
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.core.ratelimit import SlidingWindowLimiter
from app.services.ocr import OCRResult, OCRTimeoutError
from app.services.ocr_jobs import OcrJobService, TooBusyError

from .conftest import User
from .helpers import FakeEngine, image_bytes, upload_files
from .test_flows_and_authorization import API, idem, make_receipt

UP = f"{API}/receipts/upload"


# ------------------------------------------------------------------ limiter unit tests


def test_sliding_window_allows_then_blocks_then_recovers() -> None:
    now = [0.0]
    lim = SlidingWindowLimiter(clock=lambda: now[0])
    assert [lim.check("k", 3, 60) for _ in range(3)] == [None, None, None]
    retry = lim.check("k", 3, 60)
    assert retry is not None and 59 < retry <= 60
    now[0] = 61
    assert lim.check("k", 3, 60) is None


def test_limiter_keys_are_independent_and_memory_is_bounded() -> None:
    lim = SlidingWindowLimiter()
    assert lim.check("a", 1, 60) is None and lim.check("a", 1, 60) is not None
    assert lim.check("b", 1, 60) is None
    for i in range(SlidingWindowLimiter.MAX_KEYS + 500):  # attacker rotating keys
        lim.check(f"spray-{i}", 1, 60)
    assert len(lim._hits) <= SlidingWindowLimiter.MAX_KEYS


# ------------------------------------------------------------------ rate limits over HTTP


def test_upload_rate_limit_is_per_user_with_retry_after(
    make_client: Callable[..., Any], db_url: str, alice: User, mallory: User
) -> None:
    with make_client(db_url, rate_limit_upload_per_min=3) as c:
        codes = [
            c.post(UP, files=upload_files(image_bytes()), headers=alice.headers).status_code
            for _ in range(4)
        ]
        assert codes == [202, 202, 202, 429]
        blocked = c.post(UP, files=upload_files(image_bytes()), headers=alice.headers)
        assert (
            blocked.json()["error"]["code"] == "rate_limited"
            and int(blocked.headers["retry-after"]) >= 1
        )
        assert (
            c.post(UP, files=upload_files(image_bytes()), headers=mallory.headers).status_code
            == 202
        )  # others unaffected


def test_calculate_is_limited_per_client_ip_and_spoofed_xff_is_ignored(
    make_client: Callable[..., Any],
) -> None:
    body = {"currency": "PKR", "total": "100", "participants": 3}
    with make_client(rate_limit_calc_per_min=2) as c:
        codes = [
            c.post(
                f"{API}/splits/calculate", json=body, headers={"X-Forwarded-For": f"10.0.0.{i}"}
            ).status_code
            for i in range(4)
        ]
    assert codes == [200, 200, 429, 429]  # rotating a forged header does not dodge the limit


def test_trusted_proxy_hops_use_the_proxy_appended_address(make_client: Callable[..., Any]) -> None:
    body = {"currency": "PKR", "total": "100", "participants": 3}
    with make_client(rate_limit_calc_per_min=1, trusted_proxy_hops=1) as c:

        def hit(client_ip: str) -> int:
            # the client forged the first entry; the trusted proxy appended the real one last
            res = c.post(
                f"{API}/splits/calculate",
                json=body,
                headers={"X-Forwarded-For": f"6.6.6.6, {client_ip}"},
            )
            return int(res.status_code)

        assert [hit("1.1.1.1"), hit("1.1.1.1"), hit("2.2.2.2")] == [200, 429, 200]


# ------------------------------------------------------------------ OCR queue and concurrency


def test_per_user_and_global_queue_limits(
    make_client: Callable[..., Any], db_url: str, make_user: Callable[[], User]
) -> None:
    gate = threading.Event()
    u1, u2, u3 = make_user(), make_user(), make_user()
    with make_client(
        db_url, engine=FakeEngine(gate=gate), ocr_max_pending_global=3, ocr_max_pending_per_user=2
    ) as c:

        def post(u: User) -> Any:
            return c.post(UP, files=upload_files(image_bytes()), headers=u.headers)

        assert [post(u1).status_code, post(u1).status_code] == [202, 202]
        third = post(u1)
        assert (
            third.status_code == 429
            and third.json()["error"]["code"] == "ocr_busy"
            and third.headers["retry-after"] == "10"
        )
        assert post(u2).status_code == 202  # global now 3/3
        full = post(u3)
        assert full.status_code == 503 and full.json()["error"]["code"] == "ocr_busy"
        gate.set()  # let the jobs finish, capacity returns
        deadline = time.time() + 5
        while time.time() < deadline and post(u3).status_code != 202:
            time.sleep(0.05)
        assert post(u3).status_code in {202, 429}


def test_ocr_never_runs_more_than_one_job_at_a_time(
    make_client: Callable[..., Any], db_url: str, make_user: Callable[[], User]
) -> None:
    gate, engine = threading.Event(), FakeEngine()
    engine.gate = gate
    users = [make_user() for _ in range(4)]
    with make_client(db_url, engine=engine, ocr_max_pending_global=8) as c:
        ids = [
            (
                u,
                c.post(UP, files=upload_files(image_bytes()), headers=u.headers).json()["data"][
                    "job_id"
                ],
            )
            for u in users
        ]
        time.sleep(0.2)
        assert engine.running == 1  # four queued, exactly one working
        gate.set()
        for u, jid in ids:
            for _ in range(100):
                if (
                    c.get(f"{API}/receipts/jobs/{jid}", headers=u.headers).json()["data"]["status"]
                    == "done"
                ):
                    break
                time.sleep(0.05)
    assert engine.peak == 1 and engine.calls == 4


class _Failing(FakeEngine):
    def __init__(self, exc: Exception) -> None:
        super().__init__()
        self.exc = exc

    def recognize(self, image_png: bytes, *, timeout_s: float) -> OCRResult:
        raise self.exc


@pytest.mark.parametrize(
    ("exc", "code"),
    [
        (OCRTimeoutError("took too long"), "ocr_timeout"),
        (RuntimeError("boom: /secret/path"), "ocr_failed"),
    ],
)
def test_ocr_failures_become_clean_job_errors(
    make_client: Callable[..., Any], db_url: str, alice: User, exc: Exception, code: str
) -> None:
    with make_client(db_url, engine=_Failing(exc)) as c:
        jid = c.post(UP, files=upload_files(image_bytes()), headers=alice.headers).json()["data"][
            "job_id"
        ]
        for _ in range(100):
            r = c.get(f"{API}/receipts/jobs/{jid}", headers=alice.headers)
            if r.json()["data"]["status"] == "failed":
                break
            time.sleep(0.05)
    assert (
        r.json()["data"]["error_code"] == code and "secret" not in r.text and "boom" not in r.text
    )


def test_finished_jobs_expire_and_free_their_images() -> None:
    now = [0.0]
    svc = OcrJobService(FakeEngine(), ttl_s=60, clock=lambda: now[0])
    user = uuid.uuid4()
    job = svc.submit(user, Image.new("RGB", (50, 50)))
    for _ in range(100):
        got = svc.get(user, job.id)
        if got and got.status == "done":
            break
        time.sleep(0.02)
    assert got is not None and got.image is None  # decoded image released after processing
    now[0] = 120
    assert svc.get(user, job.id) is None  # expired
    svc.shutdown()


def test_busy_error_scopes() -> None:
    gate = threading.Event()
    svc = OcrJobService(FakeEngine(gate=gate), max_pending_global=2, max_pending_per_user=1)
    a, b = uuid.uuid4(), uuid.uuid4()
    svc.submit(a, Image.new("RGB", (10, 10)))
    with pytest.raises(TooBusyError) as e1:
        svc.submit(a, Image.new("RGB", (10, 10)))
    assert e1.value.scope == "user"
    svc.submit(b, Image.new("RGB", (10, 10)))
    with pytest.raises(TooBusyError) as e2:
        svc.submit(uuid.uuid4(), Image.new("RGB", (10, 10)))
    assert e2.value.scope == "global"
    gate.set()
    svc.shutdown()


# ------------------------------------------------------------------ concurrent HTTP requests hit the DB safely


def test_concurrent_identical_save_requests_create_one_split(
    client: TestClient, alice: User
) -> None:
    r = make_receipt(
        client, alice, items=[{"name": "D", "quantity": 1, "line_total": "1004.00"}], tax="0"
    )
    body, key = (
        {"receipt_id": r["id"], "participant_names": ["A", "B", "C"]},
        {"Idempotency-Key": str(uuid.uuid4())},
    )

    def call(_: int) -> Any:
        return client.post(f"{API}/splits/save", json=body, headers={**alice.headers, **key})

    with ThreadPoolExecutor(8) as pool:
        results = list(pool.map(call, range(8)))
    assert {x.status_code for x in results} == {201}
    assert sorted(x.json()["data"]["replayed"] for x in results) == [False] + [True] * 7
    assert (
        client.get(f"{API}/giveaway-box", headers=alice.headers).json()["data"][0]["balance"]
        == "0.02"
    )


def test_concurrent_different_receipts_accumulate_exactly(client: TestClient, alice: User) -> None:
    ids = [
        make_receipt(
            client, alice, items=[{"name": "D", "quantity": 1, "line_total": "1004.00"}], tax="0"
        )["id"]
        for _ in range(10)
    ]

    def call(rid: str) -> int:
        return client.post(
            f"{API}/splits/save",
            json={"receipt_id": rid, "participant_names": ["A", "B", "C"]},
            headers={**alice.headers, **idem()},
        ).status_code

    with ThreadPoolExecutor(10) as pool:
        assert set(pool.map(call, ids)) == {201}
    assert (
        client.get(f"{API}/giveaway-box", headers=alice.headers).json()["data"][0]["balance"]
        == "0.20"
    )  # 10 x 0.02
    tx = client.get(
        f"{API}/giveaway-box/transactions", params={"limit": 100}, headers=alice.headers
    ).json()["data"]["items"]
    assert len(tx) == 10 and sorted(t["balance_after"] for t in tx)[-1] == "0.20"


def test_database_outage_is_a_503_and_health_still_works(
    make_client: Callable[..., Any], alice: User
) -> None:
    with make_client("postgresql://nobody:x@127.0.0.1:1/none") as c:  # nothing listens on port 1
        assert c.get(f"{API}/health").status_code == 200
        r = c.get(f"{API}/receipts", headers=alice.headers)
    assert r.status_code == 503 and r.json()["error"]["code"] == "db_unavailable"
    assert "127.0.0.1" not in r.text and "nobody" not in r.text  # no connection details leak
