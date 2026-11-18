"""Architecture guard: the financial engine must not depend on web, OCR or database code."""

import ast
from pathlib import Path

FORBIDDEN = {
    "fastapi",
    "starlette",
    "psycopg",
    "psycopg_pool",
    "sqlalchemy",
    "PIL",
    "pytesseract",
    "httpx2",
    "app.api",
    "app.repositories",
    "app.services.ocr",
    "app.core",
}
ENGINE = Path(__file__).resolve().parents[2] / "app" / "services" / "financial_engine"


def _imports(path: Path) -> set[str]:
    found: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text())):
        if isinstance(node, ast.Import):
            found.update(a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            found.add(node.module)
    return found


def test_engine_has_no_forbidden_imports() -> None:
    files = list(ENGINE.glob("*.py"))
    assert files
    for f in files:
        bad = {i for i in _imports(f) if any(i == b or i.startswith(b + ".") for b in FORBIDDEN)}
        assert not bad, f"{f.name} imports forbidden modules: {bad}"
