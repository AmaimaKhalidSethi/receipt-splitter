"""End-to-end smoke test against a RUNNING backend (local or deployed). Standard library only.

    python scripts/smoke_test.py --base-url https://my-api.onrender.com --token "$SUPABASE_ACCESS_TOKEN"

Walks the real journey: health -> auth required -> upload a synthetic receipt -> poll OCR ->
confirm -> split -> Giveaway Box -> history. Exits non-zero on the first failed check.
The token is a Supabase access token (JWT) for a TEST user; never use a real person's account.
"""

import argparse
import io
import json
import sys
import time
import urllib.error
import urllib.request
import uuid
from typing import Any

LINES = [
    "AL-BARKAT RESTAURANT",
    "Date: 14/11/2026",
    "2 x Chicken Karahi    1,800.00",
    "Naan                     60.00",
    "Subtotal              1,860.00",
    "GST 16%                 297.60",
    "Total Rs.            2,157.60",
]


def render_receipt_png() -> bytes:
    from PIL import Image, ImageDraw, ImageFont

    font = ImageFont.load_default(size=30)
    img = Image.new("L", (900, 80 + 48 * len(LINES)), 255)
    draw = ImageDraw.Draw(img)
    for i, line in enumerate(LINES):
        draw.text((40, 40 + i * 48), line, font=font, fill=20)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def call(
    method: str,
    url: str,
    token: str | None = None,
    body: Any = None,
    raw: bytes | None = None,
    ctype: str | None = None,
    extra: dict[str, str] | None = None,
) -> tuple[int, dict[str, Any]]:
    if not url.startswith(
        ("http://", "https://")
    ):  # never let file:// or custom schemes reach urlopen
        raise ValueError("only http(s) URLs are allowed")
    data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
    headers = {"Accept": "application/json", **(extra or {})}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if data is not None:
        headers["Content-Type"] = ctype or "application/json"
    req = urllib.request.Request(url, data=data, method=method, headers=headers)  # noqa: S310  # nosec B310 - scheme validated above
    try:
        with urllib.request.urlopen(req, timeout=90) as resp:  # noqa: S310  # nosec B310
            return resp.status, json.loads(resp.read() or b"{}")
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


def check(ok: bool, label: str, detail: Any = "") -> None:
    print(f"[{'PASS' if ok else 'FAIL'}] {label}" + ("" if ok else f"  -> {detail}"))
    if not ok:
        sys.exit(1)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--base-url", required=True)
    ap.add_argument("--token", required=True)
    ap.add_argument("--skip-ocr", action="store_true", help="skip upload/OCR (e.g. no Tesseract)")
    args = ap.parse_args()
    if not args.base_url.startswith(("http://", "https://")):
        sys.exit("base-url must be http(s)")
    base, tok = args.base_url.rstrip("/") + "/api/v1", args.token
    key = lambda: {"Idempotency-Key": str(uuid.uuid4())}  # noqa: E731

    start = time.time()
    st, body = call("GET", f"{base}/health")  # may take ~1 min on a sleeping free-tier instance
    check(
        st == 200 and body.get("status") == "ok",
        f"health ({time.time() - start:.1f}s, cold starts are normal)",
        body,
    )
    st, _ = call("GET", f"{base}/receipts")
    check(st == 401, "protected endpoint rejects missing token", st)
    st, body = call("GET", f"{base}/health/ready")
    check(st == 200, "readiness: database reachable", body)
    st, body = call(
        "POST",
        f"{base}/splits/calculate",
        body={"currency": "PKR", "total": "1004", "participants": 3},
    )
    d = body.get("data", {})
    check(
        st == 200 and (d.get("base_share"), d.get("giveaway")) == ("334.66", "0.02"),
        "financial engine: 1004 PKR / 3 = 334.66 + 0.02 to Giveaway Box",
        body,
    )

    items = [
        {"name": "Chicken Karahi", "quantity": 2, "line_total": "1800.00"},
        {"name": "Naan", "quantity": 1, "line_total": "60.00"},
    ]
    tax = "297.60"
    if not args.skip_ocr:
        boundary = uuid.uuid4().hex
        png = render_receipt_png()
        raw = (
            (
                f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="receipt.png"\r\n'
                f"Content-Type: image/png\r\n\r\n"
            ).encode()
            + png
            + f"\r\n--{boundary}--\r\n".encode()
        )
        st, body = call(
            "POST",
            f"{base}/receipts/upload",
            tok,
            raw=raw,
            ctype=f"multipart/form-data; boundary={boundary}",
        )
        check(st == 202, "upload accepted (202)", body)
        job = body["data"]["job_id"]
        ocr_start = time.time()
        for _ in range(120):
            st, body = call("GET", f"{base}/receipts/jobs/{job}", tok)
            if body["data"]["status"] in {"done", "failed"}:
                break
            time.sleep(1)
        check(
            body["data"]["status"] == "done",
            f"OCR job finished in {time.time() - ocr_start:.1f}s (real OCR latency on this host)",
            body,
        )
        draft = body["data"]["draft"]
        check(
            draft["total"] == "2157.60",
            f"OCR read the total ({draft['total']}, conf {body['data']['ocr_confidence']:.0f})",
            draft,
        )
        items = [
            {"name": i["name"], "quantity": i["quantity"], "line_total": i["line_total"]}
            for i in draft["items"]
        ]
        tax = draft["tax"] or "0"

    st, body = call(
        "POST",
        f"{base}/receipts/confirm",
        tok,
        extra=key(),
        body={"currency": "PKR", "merchant": "Smoke Test", "items": items, "tax": tax},
    )
    check(st == 201, "receipt confirmed (server recomputed the total)", body)
    rid = body["data"]["id"]
    st, body = call(
        "POST",
        f"{base}/splits/save",
        tok,
        extra=key(),
        body={"receipt_id": rid, "participant_names": ["A", "B", "C", "D"]},
    )
    check(st == 201, "split saved", body)
    st, body = call("GET", f"{base}/giveaway-box", tok)
    check(st == 200, "Giveaway Box readable", body)
    st, body = call("GET", f"{base}/giveaway-box/transactions", tok)
    check(st == 200, "Giveaway Box history readable", body)
    st, _ = call("DELETE", f"{base}/receipts/{rid}", tok)
    check(st == 204, "cleanup: receipt soft-deleted")
    print("\nALL CHECKS PASSED")


if __name__ == "__main__":
    main()
