import time
import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient

from .conftest import User
from .helpers import image_bytes, upload_files

API = "/api/v1"


def idem() -> dict[str, str]:
    return {"Idempotency-Key": str(uuid.uuid4())}


def confirm_body(**over: Any) -> dict[str, Any]:
    body: dict[str, Any] = {
        "currency": "PKR",
        "merchant": "Al-Barkat",
        "receipt_date": "2026-11-14",
        "items": [
            {"name": "Karahi", "quantity": 2, "line_total": "1,800.00"},
            {"name": "Naan", "quantity": 1, "line_total": "60.00"},
        ],
        "tax": "297.60",
        "discount": "0",
        "tip": "0",
    }
    body.update(over)
    return body


def make_receipt(c: TestClient, user: User, **over: Any) -> dict[str, Any]:
    r = c.post(
        f"{API}/receipts/confirm", json=confirm_body(**over), headers={**user.headers, **idem()}
    )
    assert r.status_code == 201, r.text
    data: dict[str, Any] = r.json()["data"]
    return data


def poll(c: TestClient, user: User, job_id: str) -> dict[str, Any]:
    for _ in range(100):
        d: dict[str, Any] = c.get(f"{API}/receipts/jobs/{job_id}", headers=user.headers).json()[
            "data"
        ]
        if d["status"] in {"done", "failed"}:
            return d
        time.sleep(0.05)
    raise AssertionError("job did not finish")


# --------------------------------------------------------------------------- happy path


def test_full_journey_upload_review_confirm_split_giveaway(client: TestClient, alice: User) -> None:
    up = client.post(
        f"{API}/receipts/upload", files=upload_files(image_bytes()), headers=alice.headers
    )
    assert up.status_code == 202
    job = poll(client, alice, up.json()["data"]["job_id"])
    assert job["status"] == "done" and job["engine"] == "fake"
    draft = job["draft"]
    assert draft["total"] == "2157.60" and draft["currency"] == "PKR"
    # The user reviews the draft and confirms (here: unchanged). OCR output is only a suggestion.
    receipt = make_receipt(
        client,
        alice,
        items=[
            {"name": i["name"], "quantity": i["quantity"], "line_total": i["line_total"]}
            for i in draft["items"]
        ],
        tax=draft["tax"],
        total=draft["total"],
    )
    assert receipt["total"] == "2157.60" and receipt["subtotal"] == "1860.00"

    saved = client.post(
        f"{API}/splits/save",
        json={"receipt_id": receipt["id"], "participant_names": ["Ayesha", "Bilal", "Chand"]},
        headers={**alice.headers, **idem()},
    )
    assert saved.status_code == 201, saved.text
    data = saved.json()["data"]
    assert (
        data["split"]["base_share"] == "719.20" and data["split"]["remainder"] == "0.00"
    )  # 215760 / 3 divides evenly
    assert data["giveaway_balance"] == "0.00"


def test_remainder_flows_into_the_giveaway_box_and_history(client: TestClient, alice: User) -> None:
    receipt = make_receipt(
        client, alice, items=[{"name": "Dinner", "quantity": 1, "line_total": "1004.00"}], tax="0"
    )
    saved = client.post(
        f"{API}/splits/save",
        json={"receipt_id": receipt["id"], "participant_names": ["A", "B", "C"]},
        headers={**alice.headers, **idem()},
    ).json()["data"]
    assert [p["amount"] for p in saved["split"]["participants"]] == ["334.66"] * 3
    assert saved["split"]["giveaway"] == "0.02" and saved["giveaway_balance"] == "0.02"
    boxes = client.get(f"{API}/giveaway-box", headers=alice.headers).json()["data"]
    assert [(b["currency"], b["balance"]) for b in boxes] == [("PKR", "0.02")]
    tx = client.get(f"{API}/giveaway-box/transactions", headers=alice.headers).json()["data"]
    assert [(t["amount"], t["balance_after"], t["kind"]) for t in tx["items"]] == [
        ("0.02", "0.02", "deposit")
    ]
    got = client.get(f"{API}/receipts/{receipt['id']}", headers=alice.headers).json()["data"]
    assert got["split"]["id"] == saved["split"]["id"]


def test_round_robin_policy_over_the_api(client: TestClient, alice: User) -> None:
    receipt = make_receipt(
        client, alice, items=[{"name": "Dinner", "quantity": 1, "line_total": "1004.00"}], tax="0"
    )
    saved = client.post(
        f"{API}/splits/save",
        json={
            "receipt_id": receipt["id"],
            "participant_names": ["A", "B", "C"],
            "policy": "round_robin",
        },
        headers={**alice.headers, **idem()},
    ).json()["data"]
    assert [p["amount"] for p in saved["split"]["participants"]] == ["334.67", "334.67", "334.66"]
    assert saved["giveaway_balance"] == "0.00"


def test_calculate_spec_example_is_public(client: TestClient) -> None:
    r = client.post(
        f"{API}/splits/calculate", json={"currency": "PKR", "total": "1004", "participants": 3}
    )
    assert r.status_code == 200
    d = r.json()["data"]
    assert (d["base_share"], d["remainder"], d["giveaway"], d["shares"]) == (
        "334.66",
        "0.02",
        "0.02",
        ["334.66"] * 3,
    )


def test_pagination_walks_all_receipts_without_duplicates(client: TestClient, alice: User) -> None:
    ids = [make_receipt(client, alice)["id"] for _ in range(5)]
    seen: list[str] = []
    cursor = None
    while True:
        params: dict[str, Any] = {"limit": 2, **({"cursor": cursor} if cursor else {})}
        page = client.get(f"{API}/receipts", params=params, headers=alice.headers).json()["data"]
        seen += [i["id"] for i in page["items"]]
        cursor = page["next_cursor"]
        if not cursor:
            break
    assert sorted(seen) == sorted(ids) and len(seen) == len(set(seen))


def test_deleting_a_receipt_hides_it_but_keeps_the_ledger(client: TestClient, alice: User) -> None:
    r = make_receipt(
        client, alice, items=[{"name": "D", "quantity": 1, "line_total": "1004.00"}], tax="0"
    )
    client.post(
        f"{API}/splits/save",
        json={"receipt_id": r["id"], "participant_names": ["A", "B", "C"]},
        headers={**alice.headers, **idem()},
    )
    assert client.delete(f"{API}/receipts/{r['id']}", headers=alice.headers).status_code == 204
    assert client.get(f"{API}/receipts/{r['id']}", headers=alice.headers).status_code == 404
    assert client.delete(f"{API}/receipts/{r['id']}", headers=alice.headers).status_code == 404
    assert (
        client.get(f"{API}/giveaway-box", headers=alice.headers).json()["data"][0]["balance"]
        == "0.02"
    )


# --------------------------------------------------------------------------- idempotency


def test_confirm_is_idempotent(client: TestClient, alice: User) -> None:
    key = {"Idempotency-Key": str(uuid.uuid4())}
    a = client.post(
        f"{API}/receipts/confirm", json=confirm_body(), headers={**alice.headers, **key}
    )
    b = client.post(
        f"{API}/receipts/confirm", json=confirm_body(), headers={**alice.headers, **key}
    )
    assert (a.status_code, b.status_code) == (201, 200)
    assert a.json()["data"]["id"] == b.json()["data"]["id"]
    assert len(client.get(f"{API}/receipts", headers=alice.headers).json()["data"]["items"]) == 1


def test_save_split_is_idempotent_and_never_double_deposits(
    client: TestClient, alice: User
) -> None:
    r = make_receipt(
        client, alice, items=[{"name": "D", "quantity": 1, "line_total": "1004.00"}], tax="0"
    )
    body = {"receipt_id": r["id"], "participant_names": ["A", "B", "C"]}
    key = {"Idempotency-Key": str(uuid.uuid4())}
    first = client.post(f"{API}/splits/save", json=body, headers={**alice.headers, **key}).json()[
        "data"
    ]
    again = client.post(f"{API}/splits/save", json=body, headers={**alice.headers, **key}).json()[
        "data"
    ]
    assert (first["replayed"], again["replayed"]) == (False, True)
    assert first["split"]["id"] == again["split"]["id"] and again["giveaway_balance"] == "0.02"


def test_second_split_of_the_same_receipt_with_a_new_key_is_a_409(
    client: TestClient, alice: User
) -> None:
    r = make_receipt(client, alice)
    body = {"receipt_id": r["id"], "participant_names": ["A", "B"]}
    assert (
        client.post(
            f"{API}/splits/save", json=body, headers={**alice.headers, **idem()}
        ).status_code
        == 201
    )
    dup = client.post(f"{API}/splits/save", json=body, headers={**alice.headers, **idem()})
    assert dup.status_code == 409 and dup.json()["error"]["code"] == "already_split"


def test_idempotency_key_is_required_and_must_be_a_uuid(client: TestClient, alice: User) -> None:
    assert (
        client.post(
            f"{API}/receipts/confirm", json=confirm_body(), headers=alice.headers
        ).status_code
        == 422
    )
    bad = client.post(
        f"{API}/receipts/confirm",
        json=confirm_body(),
        headers={**alice.headers, "Idempotency-Key": "abc"},
    )
    assert bad.status_code == 422


# --------------------------------------------------------------------------- authorization (BOLA)

PROTECTED = [
    ("POST", "/receipts/upload"),
    ("GET", f"/receipts/jobs/{uuid.uuid4()}"),
    ("POST", "/receipts/confirm"),
    ("GET", "/receipts"),
    ("GET", f"/receipts/{uuid.uuid4()}"),
    ("DELETE", f"/receipts/{uuid.uuid4()}"),
    ("POST", "/splits/save"),
    ("GET", "/giveaway-box"),
    ("GET", "/giveaway-box/transactions"),
]


@pytest.mark.parametrize(("method", "path"), PROTECTED)
def test_every_protected_endpoint_requires_a_token(
    client: TestClient, method: str, path: str
) -> None:
    r = client.request(method, f"{API}{path}")
    assert r.status_code == 401 and r.json()["error"]["code"] == "unauthorized"


def test_users_cannot_touch_each_others_receipts(
    client: TestClient, alice: User, mallory: User
) -> None:
    r = make_receipt(
        client, alice, items=[{"name": "D", "quantity": 1, "line_total": "1004.00"}], tax="0"
    )
    client.post(
        f"{API}/splits/save",
        json={"receipt_id": r["id"], "participant_names": ["A", "B", "C"]},
        headers={**alice.headers, **idem()},
    )
    missing = client.get(f"{API}/receipts/{uuid.uuid4()}", headers=mallory.headers)
    assert (
        client.get(f"{API}/receipts/{r['id']}", headers=mallory.headers).json() == missing.json()
    )  # indistinguishable
    assert client.delete(f"{API}/receipts/{r['id']}", headers=mallory.headers).status_code == 404
    steal = client.post(
        f"{API}/splits/save",
        json={"receipt_id": r["id"], "participant_names": ["M"]},
        headers={**mallory.headers, **idem()},
    )
    assert steal.status_code == 404
    assert client.get(f"{API}/receipts", headers=mallory.headers).json()["data"]["items"] == []
    assert client.get(f"{API}/giveaway-box", headers=mallory.headers).json()["data"] == []
    assert (
        client.get(f"{API}/giveaway-box/transactions", headers=mallory.headers).json()["data"][
            "items"
        ]
        == []
    )
    # and Alice still has everything
    assert client.get(f"{API}/receipts/{r['id']}", headers=alice.headers).status_code == 200


def test_user_id_in_the_body_is_rejected_not_trusted(
    client: TestClient, alice: User, mallory: User
) -> None:
    r = client.post(
        f"{API}/receipts/confirm",
        json=confirm_body(user_id=str(alice.id)),
        headers={**mallory.headers, **idem()},
    )
    assert r.status_code == 422


def test_ocr_jobs_are_private_to_their_owner(
    client: TestClient, alice: User, mallory: User
) -> None:
    job_id = client.post(
        f"{API}/receipts/upload", files=upload_files(image_bytes()), headers=alice.headers
    ).json()["data"]["job_id"]
    stolen = client.get(f"{API}/receipts/jobs/{job_id}", headers=mallory.headers)
    unknown = client.get(f"{API}/receipts/jobs/{uuid.uuid4()}", headers=mallory.headers)
    assert stolen.status_code == 404 and stolen.json() == unknown.json()


# --------------------------------------------------------------------------- validation & mass assignment


@pytest.mark.parametrize(
    ("override", "code"),
    [
        ({"tax": "-5"}, "invalid_amount"),
        ({"tax": "1.005"}, "invalid_amount"),  # more decimals than PKR allows: refuse, don't round
        ({"tax": "abc"}, "invalid_amount"),
        ({"tax": "١٢٣"}, "invalid_amount"),  # non-ASCII digits
        ({"currency": "KWD"}, "unsupported_currency"),  # known but not enabled
        ({"currency": "XXX"}, "unsupported_currency"),
        ({"discount": "99999.00"}, "invalid_receipt_total"),  # discount exceeds everything
        ({"total": "1.00"}, "total_mismatch"),  # typo guard
        ({"subtotal": "5.00"}, "subtotal_mismatch"),
        ({"items": [], "subtotal": None}, "subtotal_required"),
    ],
)
def test_bad_receipts_are_rejected_with_specific_codes(
    client: TestClient, alice: User, override: dict[str, Any], code: str
) -> None:
    r = client.post(
        f"{API}/receipts/confirm",
        json=confirm_body(**override),
        headers={**alice.headers, **idem()},
    )
    assert r.status_code == 422 and r.json()["error"]["code"] == code, r.text


@pytest.mark.parametrize(
    "bad",
    [
        {"tax": 297.6},
        {"tax": None},
        {"items": "x"},
        {"items": [{"name": "", "line_total": "1"}]},
        {"currency": "pkr"},
        {"total_minor": 1},
        {"balance": "1"},
        {"id": str(uuid.uuid4())},
    ],
)
def test_schema_violations_and_unknown_fields_are_422(
    client: TestClient, alice: User, bad: dict[str, Any]
) -> None:
    r = client.post(
        f"{API}/receipts/confirm", json=confirm_body(**bad), headers={**alice.headers, **idem()}
    )
    assert r.status_code == 422 and r.json()["error"]["code"] == "validation_error"


def test_client_cannot_dictate_split_amounts(client: TestClient, alice: User) -> None:
    r = make_receipt(client, alice)
    for extra in ({"amounts": ["0.01"]}, {"giveaway": "999"}, {"base_share": "1"}, {"total": "1"}):
        res = client.post(
            f"{API}/splits/save",
            json={"receipt_id": r["id"], "participant_names": ["A", "B"], **extra},
            headers={**alice.headers, **idem()},
        )
        assert res.status_code == 422


@pytest.mark.parametrize("participants", [0, -1, 1001, 2.5, "3", None])
def test_calculate_rejects_bad_participant_counts(client: TestClient, participants: Any) -> None:
    assert (
        client.post(
            f"{API}/splits/calculate",
            json={"currency": "PKR", "total": "100", "participants": participants},
        ).status_code
        == 422
    )


@pytest.mark.parametrize("total", ["0", "-1", "1e3", "NaN", "10000000000.01", "SECRET-MARKER"])
def test_calculate_rejects_bad_totals_without_echoing_input(client: TestClient, total: str) -> None:
    r = client.post(
        f"{API}/splits/calculate", json={"currency": "PKR", "total": total, "participants": 3}
    )
    assert r.status_code == 422 and total not in r.text


def test_zero_decimal_currency_is_structurally_supported_but_disabled(client: TestClient) -> None:
    r = client.post(
        f"{API}/splits/calculate", json={"currency": "JPY", "total": "1000", "participants": 3}
    )
    assert r.status_code == 422 and r.json()["error"]["code"] == "unsupported_currency"


# --------------------------------------------------------------------------- injection & output safety

SQLI = "x'); DROP TABLE receipts; UPDATE giveaway_boxes SET balance_minor=999999;--"
XSS = "<script>alert(document.cookie)</script><img src=x onerror=alert(1)>"


def test_sql_injection_strings_are_stored_as_inert_text(client: TestClient, alice: User) -> None:
    r = make_receipt(
        client,
        alice,
        merchant=SQLI,
        items=[{"name": SQLI, "quantity": 1, "line_total": "1004.00"}],
        tax="0",
    )
    assert r["merchant"] == SQLI and r["items"][0]["name"] == SQLI
    saved = client.post(
        f"{API}/splits/save",
        json={"receipt_id": r["id"], "participant_names": [SQLI, "B", "C"]},
        headers={**alice.headers, **idem()},
    ).json()["data"]
    assert saved["split"]["participants"][0]["name"] == SQLI and saved["giveaway_balance"] == "0.02"
    assert (
        client.get(f"{API}/receipts", headers=alice.headers).status_code == 200
    )  # tables still exist


@pytest.mark.parametrize("cursor", ["' OR 1=1--", "abc", "MXwy", "%00"])
def test_pagination_cursor_cannot_be_abused(client: TestClient, alice: User, cursor: str) -> None:
    r = client.get(f"{API}/receipts", params={"cursor": cursor}, headers=alice.headers)
    assert r.status_code == 422 and r.json()["error"]["code"] == "invalid_cursor"


def test_query_parameters_are_validated(client: TestClient, alice: User) -> None:
    for params in (
        {"limit": 0},
        {"limit": 101},
        {"currency": "PKR' OR '1'='1"},
        {"currency": "pkr"},
    ):
        assert (
            client.get(
                f"{API}/giveaway-box/transactions", params=params, headers=alice.headers
            ).status_code
            == 422
        )


def test_xss_payloads_are_returned_as_plain_json_never_html(
    client: TestClient, alice: User
) -> None:
    r = make_receipt(client, alice, merchant=XSS)
    res = client.get(f"{API}/receipts/{r['id']}", headers=alice.headers)
    assert res.headers["content-type"].startswith("application/json")
    assert (
        res.headers["x-content-type-options"] == "nosniff" and res.json()["data"]["merchant"] == XSS
    )
