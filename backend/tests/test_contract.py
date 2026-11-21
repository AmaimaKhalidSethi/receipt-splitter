"""Contract test: the frontend's TypeScript interfaces must match the backend's OpenAPI schemas.

Field names are compared (TypeScript has no runtime schema), so renaming or adding a response field
on one side without the other fails CI instead of failing silently in a user's browser.
"""

import re
from pathlib import Path
from typing import Any

import pytest

from app.core.config import Settings
from app.main import create_app

TS_FILE = Path(__file__).resolve().parents[2] / "frontend" / "src" / "types" / "api.ts"

# TypeScript interface -> OpenAPI component schema
PAIRS = {
    "HealthResponse": "HealthResponse",
    "Job": "JobOut",
    "Draft": "DraftOut",
    "DraftItem": "DraftItemOut",
    "DraftWarning": "WarningOut",
    "Receipt": "ReceiptOut",
    "ReceiptItem": "ItemOut",
    "ReceiptSummary": "ReceiptSummaryOut",
    "Split": "SplitOut",
    "Participant": "ParticipantOut",
    "Calculation": "CalculationOut",
    "SavedSplit": "SavedSplitOut",
    "Box": "BoxOut",
    "Transaction": "TransactionOut",
}
# Request bodies: the client may omit optional fields it never sends, but must send every
# required one and must not invent fields (the backend forbids unknown keys).
REQUESTS = {"ConfirmItem": "ItemIn", "ConfirmReceiptBody": "ConfirmReceiptIn"}


def ts_interfaces() -> dict[str, set[str]]:
    text = TS_FILE.read_text()
    out: dict[str, set[str]] = {}
    for m in re.finditer(r"export interface (\w+)(?:<\w+>)?\s*\{", text):
        depth, i = 1, m.end()
        while depth:
            depth += {"{": 1, "}": -1}.get(text[i], 0)
            i += 1
        body = text[m.end() : i - 1]
        fields: set[str] = set()
        level = 0
        for token in re.finditer(r"[{}]|(\w+)\??\s*:", body):
            if token.group(0) == "{":
                level += 1
            elif token.group(0) == "}":
                level -= 1
            elif level == 0 and token.group(1):
                fields.add(token.group(1))
        out[m.group(1)] = fields
    return out


@pytest.fixture(scope="module")
def schemas() -> dict[str, Any]:
    app = create_app(Settings(_env_file=None, environment="test"))
    components: dict[str, Any] = app.openapi()["components"]["schemas"]
    return components


@pytest.mark.parametrize(("ts_name", "api_name"), PAIRS.items())
def test_frontend_type_matches_backend_schema(
    ts_name: str, api_name: str, schemas: dict[str, Any]
) -> None:
    ts = ts_interfaces()
    assert ts_name in ts, f"{ts_name} missing from frontend/src/types/api.ts"
    assert api_name in schemas, f"{api_name} missing from the OpenAPI schema"
    backend = set(schemas[api_name]["properties"])
    assert ts[ts_name] == backend, (
        f"{ts_name} vs {api_name}: only-frontend={ts[ts_name] - backend}, only-backend={backend - ts[ts_name]}"
    )


@pytest.mark.parametrize(("ts_name", "api_name"), REQUESTS.items())
def test_frontend_request_type_is_accepted_by_backend_schema(
    ts_name: str, api_name: str, schemas: dict[str, Any]
) -> None:
    ts = ts_interfaces()[ts_name]
    props = set(schemas[api_name]["properties"])
    required = set(schemas[api_name].get("required", []))
    assert ts <= props, f"frontend sends unknown fields: {ts - props}"
    assert required <= ts, f"frontend omits required fields: {required - ts}"
