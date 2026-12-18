"""Contract tests (FR-21): Schemathesis generates requests from the committed OpenAPI document's
source, the running app, and checks every response against it (status codes, content types,
response schemas, no server errors, valid data accepted and invalid data rejected).

Every operation runs against the slice-served app, except /ask, which needs the served catalogue
(ADR-0023) and runs against the catalogue-served app on the browser engine's fixture.
"""

from __future__ import annotations

import pytest

schemathesis = pytest.importorskip("schemathesis")
pytest.importorskip("fastapi")

from hypothesis import HealthCheck, settings  # noqa: E402

from tests.serving import PARAMS, ROOT, served  # noqa: E402
from whyfinder.serve.app import RateLimiter, create_app  # noqa: E402
from whyfinder.serve.model import ServedModel  # noqa: E402

UNLIMITED = {"explain": 10**9, "ask": 10**9, "default": 10**9}
APP = create_app(served(with_reviews=True), git_sha="contract", limiter=RateLimiter(UNLIMITED))
CATALOGUE_APP = create_app(
    ServedModel.load_catalogue(ROOT / "web/src/engine/__fixtures__/catalogue", PARAMS),
    git_sha="contract",
    limiter=RateLimiter(UNLIMITED),
)
schema = schemathesis.openapi.from_asgi("/openapi.json", APP).exclude(path="/ask")
catalogue_schema = schemathesis.openapi.from_asgi("/openapi.json", CATALOGUE_APP).include(
    path="/ask"
)


@schema.parametrize()
@settings(max_examples=40, deadline=None, suppress_health_check=list(HealthCheck))
def test_the_api_keeps_its_contract(case: schemathesis.Case) -> None:
    case.call_and_validate()


@catalogue_schema.parametrize()
@settings(max_examples=40, deadline=None, suppress_health_check=list(HealthCheck))
def test_the_ask_box_keeps_its_contract(case: schemathesis.Case) -> None:
    case.call_and_validate()
