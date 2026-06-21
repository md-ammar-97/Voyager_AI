"""In-process backend contract checks that do not require a running server."""

from __future__ import annotations

import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "backend"

for path in (ROOT, BACKEND):
    path_text = str(path)
    if path_text not in sys.path:
        sys.path.insert(0, path_text)


def test_openapi_schema_matches_action_contract():
    from scripts.validate_openapi import (
        _assert_action_compatibility,
        _assert_no_nullable_anyof,
        _assert_operation_ids,
        _load_schema,
        _validate_with_library,
    )

    schema = _load_schema()
    errors: list[str] = []
    errors.extend(_validate_with_library(schema))
    errors.extend(_assert_operation_ids(schema))
    errors.extend(_assert_no_nullable_anyof(schema))
    errors.extend(_assert_action_compatibility(schema))

    assert errors == []


def test_app_registers_core_routes():
    from app.main import create_app

    app = create_app()
    routes = {getattr(route, "path", "") for route in app.routes}

    assert "/health" in routes
    assert "/api/v1/plans" in routes
    assert "/api/v1/plans/{request_id}" in routes
    assert "/api/v1/plans/{request_id}/stream" in routes
    assert "/api/v1/plans/{request_id}/refine" in routes
    assert "/openapi.json" in routes
