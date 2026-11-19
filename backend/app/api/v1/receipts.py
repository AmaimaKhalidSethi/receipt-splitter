"""Receipt endpoints: upload (async OCR), job polling, confirm, list/get/delete."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Query, Response, UploadFile

from app.api.deps import ApiLimit, IdempotencyKey, JobsDep, RepoDep, SettingsDep, UploadLimit
from app.api.v1.presenters import receipt_out, summary_out
from app.core.auth import UserId
from app.core.errors import AppError
from app.repositories.postgres import decode_cursor
from app.schemas.api import (
    ConfirmReceiptIn,
    DraftItemOut,
    DraftOut,
    JobOut,
    Page,
    ReceiptOut,
    ReceiptSummaryOut,
    UploadAccepted,
    WarningOut,
)
from app.schemas.common import Envelope, Limit
from app.services.financial_engine import (
    DEFAULT_REGISTRY,
    compute_total_minor,
    parse_amount,
)
from app.services.ocr_jobs import TooBusyError
from app.services.upload_validation import read_bounded, validate_image

router = APIRouter(prefix="/receipts", tags=["receipts"])


@router.post(
    "/upload", status_code=202, response_model=Envelope[UploadAccepted], dependencies=[UploadLimit]
)
def upload_receipt(
    file: UploadFile, user: UserId, jobs: JobsDep, settings: SettingsDep, response: Response
) -> Envelope[UploadAccepted]:
    """Validate the image, queue OCR, return 202 with a job id to poll. Nothing is stored."""
    data = read_bounded(file.file, settings.max_upload_bytes)
    image = validate_image(
        data,
        file.filename,
        file.content_type,
        max_pixels=settings.upload_max_pixels,
        max_side=settings.upload_max_side,
    )
    try:
        job = jobs.submit(user, image)
    except TooBusyError as busy:
        status = 429 if busy.scope == "user" else 503
        raise AppError(
            status,
            "ocr_busy",
            "The OCR queue is full. Please retry shortly.",
            headers={"Retry-After": "10"},
        ) from None
    response.headers["Location"] = f"/api/v1/receipts/jobs/{job.id}"
    return Envelope(data=UploadAccepted(job_id=job.id))


@router.get("/jobs/{job_id}", response_model=Envelope[JobOut], dependencies=[ApiLimit])
def get_job(job_id: uuid.UUID, user: UserId, jobs: JobsDep) -> Envelope[JobOut]:
    job = jobs.get(user, job_id)
    if job is None:  # missing, expired and someone-else's all look identical
        raise AppError(404, "job_not_found", "Job not found.")
    if job.status != "done" or job.result is None:
        return Envelope(data=JobOut(job_id=job.id, status=job.status, error_code=job.error_code))
    d, r = job.result.draft, job.result
    draft = DraftOut(
        merchant=d.merchant,
        receipt_date=d.receipt_date,
        currency=d.currency,
        items=[
            DraftItemOut(
                name=i.name, quantity=i.quantity, line_total=i.line_total, confidence=i.confidence
            )
            for i in d.items
        ],
        subtotal=d.subtotal,
        tax=d.tax,
        tax_included=d.tax_included,
        discount=d.discount,
        tip=d.tip,
        total=d.total,
        suggested_total=d.suggested_total,
        warnings=[WarningOut(code=w.code, message=w.message) for w in d.warnings],
        field_confidence=d.field_confidence,
    )
    return Envelope(
        data=JobOut(
            job_id=job.id,
            status="done",
            draft=draft,
            ocr_confidence=r.ocr_confidence,
            rotation_degrees=r.rotation_degrees,
            engine=r.engine,
        )
    )


@router.post(
    "/confirm", status_code=201, response_model=Envelope[ReceiptOut], dependencies=[ApiLimit]
)
def confirm_receipt(
    body: ConfirmReceiptIn, key: IdempotencyKey, user: UserId, repo: RepoDep, response: Response
) -> Envelope[ReceiptOut]:
    """Persist what the USER confirmed. The server re-parses every amount with the strict integer
    parser and recomputes the total itself; OCR text never reaches this point as money."""
    currency = DEFAULT_REGISTRY.get(body.currency)
    items = [(i.name, i.quantity, parse_amount(i.line_total, currency)) for i in body.items]
    tax = parse_amount(body.tax, currency)
    discount = parse_amount(body.discount, currency)
    tip = parse_amount(body.tip, currency)
    if items:
        subtotal = sum(i[2] for i in items)
        if body.subtotal is not None and parse_amount(body.subtotal, currency) != subtotal:
            raise AppError(
                422, "subtotal_mismatch", "Subtotal does not equal the sum of the items."
            )
    elif body.subtotal is not None:
        subtotal = parse_amount(body.subtotal, currency)
    else:
        raise AppError(422, "subtotal_required", "Provide line items or a subtotal.")
    total = compute_total_minor([subtotal], tax, discount, tip)
    if body.total is not None and parse_amount(body.total, currency) != total:
        raise AppError(
            422, "total_mismatch", "Total does not equal subtotal + tax + tip - discount."
        )
    receipt_id, replayed = repo.create_receipt(
        user,
        key,
        currency=body.currency,
        merchant=body.merchant,
        receipt_date=body.receipt_date,
        subtotal=subtotal,
        tax=tax,
        discount=discount,
        tip=tip,
        total=total,
        items=items,
    )
    row = repo.get_receipt(user, receipt_id)
    if row is None:
        raise AppError(404, "receipt_not_found", "Receipt not found.")
    response.status_code = 200 if replayed else 201
    return Envelope(data=receipt_out(row))


@router.get("", response_model=Envelope[Page[ReceiptSummaryOut]], dependencies=[ApiLimit])
def list_receipts(
    user: UserId, repo: RepoDep, limit: Annotated[Limit, Query()] = 20, cursor: str | None = None
) -> Envelope[Page[ReceiptSummaryOut]]:
    rows, nxt = repo.list_receipts(user, limit, decode_cursor(cursor))
    return Envelope(data=Page(items=[summary_out(r) for r in rows], next_cursor=nxt))


@router.get("/{receipt_id}", response_model=Envelope[ReceiptOut], dependencies=[ApiLimit])
def get_receipt(receipt_id: uuid.UUID, user: UserId, repo: RepoDep) -> Envelope[ReceiptOut]:
    row = repo.get_receipt(user, receipt_id)
    if row is None:
        raise AppError(404, "receipt_not_found", "Receipt not found.")
    return Envelope(data=receipt_out(row))


@router.delete("/{receipt_id}", status_code=204, dependencies=[ApiLimit])
def delete_receipt(receipt_id: uuid.UUID, user: UserId, repo: RepoDep) -> Response:
    """Soft delete: the receipt disappears for the user but the Giveaway Box ledger is untouched."""
    if not repo.soft_delete_receipt(user, receipt_id):
        raise AppError(404, "receipt_not_found", "Receipt not found.")
    return Response(status_code=204)
