"""The SPA's CSP must stay as strict as the code allows: no 'unsafe-inline'/'unsafe-eval' for scripts,
and none for styles as long as the source contains no inline styles (a static guard for both)."""

import json
import re
from pathlib import Path

FRONTEND = Path(__file__).resolve().parents[2] / "frontend"


def csp() -> dict[str, list[str]]:
    config = json.loads((FRONTEND / "vercel.json").read_text())
    header = next(
        h["value"]
        for block in config["headers"]
        for h in block["headers"]
        if h["key"] == "Content-Security-Policy"
    )
    return {d.split()[0]: d.split()[1:] for d in (x.strip() for x in header.split(";")) if d}


def test_scripts_never_allow_inline_or_eval() -> None:
    policy = csp()
    assert policy["script-src"] == ["'self'"]
    for directive, values in policy.items():
        assert "'unsafe-eval'" not in values, directive


def test_styles_do_not_need_unsafe_inline_because_the_source_has_no_inline_styles() -> None:
    assert "'unsafe-inline'" not in csp()["style-src"]
    offenders = [
        f"{p.relative_to(FRONTEND)}:{n}"
        for p in (FRONTEND / "src").rglob("*.ts*")
        for n, line in enumerate(p.read_text().splitlines(), 1)
        if re.search(r"\bstyle\s*=|\bstyle\s*:|dangerouslySetInnerHTML|\.innerHTML\s*=", line)
    ]
    assert not offenders, (
        f"inline styles / raw HTML found (would need CSP 'unsafe-inline'): {offenders}"
    )


def test_framing_and_base_uri_are_locked_down() -> None:
    policy = csp()
    assert policy["frame-ancestors"] == ["'none'"] and policy["base-uri"] == ["'self'"]
    assert all(v != "*" for values in policy.values() for v in values)
