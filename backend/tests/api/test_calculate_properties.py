"""Property test through the real HTTP layer: for ANY valid input, the API response conserves money."""

from collections.abc import Callable, Iterator
from decimal import Decimal
from typing import Any

import pytest
from fastapi.testclient import TestClient
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

PKR_CENTS = st.integers(min_value=1, max_value=10**12)
PEOPLE = st.integers(min_value=1, max_value=1000)
POLICY = st.sampled_from(["giveaway_box", "round_robin"])


@pytest.fixture(scope="module")
def api(make_client: Callable[..., Any]) -> Iterator[TestClient]:
    with make_client(rate_limit_calc_per_min=10**9) as c:
        yield c


def amount(minor: int) -> str:
    return f"{minor // 100}.{minor % 100:02d}"


@pytest.fixture(scope="module")
def make_client(ec_key: Any) -> Callable[..., Any]:
    from contextlib import contextmanager

    from app.core.auth import JwtVerifier
    from app.core.config import Settings
    from app.main import create_app

    from .helpers import AUDIENCE, ISSUER, FakeEngine, StubJwks

    @contextmanager
    def factory(**overrides: Any) -> Iterator[TestClient]:
        s = Settings(
            _env_file=None, environment="test", supabase_url="https://test.supabase.co", **overrides
        )
        app = create_app(
            s,
            verifier=JwtVerifier(issuer=ISSUER, audience=AUDIENCE, jwks_client=StubJwks(ec_key)),
            engine=FakeEngine(),
        )
        with TestClient(app) as client:
            yield client

    return factory


@settings(
    max_examples=150, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture]
)
@given(PKR_CENTS, PEOPLE, POLICY)
def test_api_conserves_money_for_any_input(
    api: TestClient, minor: int, people: int, policy: str
) -> None:
    r = api.post(
        "/api/v1/splits/calculate",
        json={"currency": "PKR", "total": amount(minor), "participants": people, "policy": policy},
    )
    assert r.status_code == 200
    d = r.json()["data"]
    paid = sum(Decimal(s) for s in d["shares"])
    assert (
        paid + Decimal(d["giveaway"]) == Decimal(d["total"]) == Decimal(amount(minor))
    )  # exact Decimal, no floats
    assert len(d["shares"]) == people == d["participant_count"]
    assert Decimal(d["remainder"]) < Decimal(people) / 100 or people == 1
