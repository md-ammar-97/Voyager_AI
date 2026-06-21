"""Validate Voyager AI's patched OpenAPI schema for CI.

This script intentionally imports the FastAPI app in-process instead of
requiring a running backend. It validates the generated schema, checks the
ChatGPT-action compatibility patch, and catches duplicate/missing operationIds.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"


REQUIRED_OPERATION_IDS = {
    ("post", "/api/v1/plans"): "createPlan",
    ("get", "/api/v1/plans/{request_id}"): "getPlanStatus",
    ("get", "/api/v1/plans/{request_id}/stream"): "streamPlan",
    ("patch", "/api/v1/plans/{request_id}/refine"): "refinePlan",
    ("post", "/api/v1/plans/{request_id}/delivery"): "requestDelivery",
    ("get", "/api/v1/plans/{request_id}/delivery/{delivery_id}"): "getDeliveryStatus",
}


def _add_backend_to_path() -> None:
    backend_path = str(BACKEND)
    if backend_path not in sys.path:
        sys.path.insert(0, backend_path)


def _load_schema() -> dict[str, Any]:
    os.environ.setdefault("ENVIRONMENT", "ci")
    os.environ.setdefault("DATABASE_URL", "postgresql://voyager:voyager@localhost:5432/voyager")
    os.environ.setdefault("REDIS_URL", "redis://localhost:6379/0")
    os.environ.setdefault("GROQ_API_KEY", "")
    os.environ.setdefault("SECRET_KEY", "ci-secret-change-me-32-characters")
    os.environ.setdefault("VOYAGER_PRODUCTION_URL", "https://api.voyager-ai.com")

    _add_backend_to_path()

    from app.main import create_app
    from app.mcp.openapi_patch import patch_openapi_schema

    app = create_app()
    return patch_openapi_schema(app.openapi())


def _walk(value: Any, path: str = "$"):
    yield path, value
    if isinstance(value, dict):
        for key, item in value.items():
            yield from _walk(item, f"{path}.{key}")
    elif isinstance(value, list):
        for index, item in enumerate(value):
            yield from _walk(item, f"{path}[{index}]")


def _assert_no_nullable_anyof(schema: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    for path, value in _walk(schema):
        if not isinstance(value, dict) or "anyOf" not in value:
            continue
        any_of = value.get("anyOf")
        if isinstance(any_of, list) and any(
            isinstance(item, dict) and item.get("type") == "null" for item in any_of
        ):
            errors.append(f"{path} still contains anyOf null")
    return errors


def _assert_operation_ids(schema: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    seen: dict[str, str] = {}

    for path, path_item in schema.get("paths", {}).items():
        if not isinstance(path_item, dict):
            continue
        for method, operation in path_item.items():
            if method not in {"get", "post", "put", "patch", "delete"}:
                continue
            if not isinstance(operation, dict):
                continue

            operation_id = operation.get("operationId")
            route = f"{method.upper()} {path}"
            if not operation_id:
                errors.append(f"{route} is missing operationId")
                continue
            if operation_id in seen:
                errors.append(f"{route} duplicates operationId {operation_id} from {seen[operation_id]}")
            seen[operation_id] = route

    for key, expected_id in REQUIRED_OPERATION_IDS.items():
        method, path = key
        operation = schema.get("paths", {}).get(path, {}).get(method)
        if not operation:
            errors.append(f"Required action route {method.upper()} {path} is missing")
            continue
        actual_id = operation.get("operationId")
        if actual_id != expected_id:
            errors.append(
                f"{method.upper()} {path} operationId is {actual_id!r}; expected {expected_id!r}"
            )

    return errors


def _assert_action_compatibility(schema: dict[str, Any]) -> list[str]:
    errors: list[str] = []

    servers = schema.get("servers")
    if not isinstance(servers, list) or not servers or not servers[0].get("url"):
        errors.append("schema.servers[0].url is required for GPT Actions imports")

    for path, path_item in schema.get("paths", {}).items():
        if not isinstance(path_item, dict):
            continue
        for method, operation in path_item.items():
            if method not in {"get", "post", "put", "patch", "delete"}:
                continue
            if not isinstance(operation, dict):
                continue
            route = f"{method.upper()} {path}"
            if not operation.get("description"):
                errors.append(f"{route} is missing description")
            if method == "get" and "requestBody" in operation:
                errors.append(f"{route} has requestBody on GET")

    return errors


def _validate_with_library(schema: dict[str, Any]) -> list[str]:
    try:
        from openapi_spec_validator import validate
    except Exception:
        return ["openapi-spec-validator is not installed"]

    try:
        validate(schema)
    except Exception as exc:
        return [f"openapi-spec-validator failed: {exc}"]
    return []


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--write", type=Path, help="Optional path to write the patched schema JSON")
    args = parser.parse_args()

    schema = _load_schema()
    errors: list[str] = []
    errors.extend(_validate_with_library(schema))
    errors.extend(_assert_operation_ids(schema))
    errors.extend(_assert_no_nullable_anyof(schema))
    errors.extend(_assert_action_compatibility(schema))

    if args.write:
        args.write.parent.mkdir(parents=True, exist_ok=True)
        args.write.write_text(json.dumps(schema, indent=2, sort_keys=True), encoding="utf-8")

    if errors:
        print("OpenAPI validation failed:")
        for error in errors:
            print(f"- {error}")
        return 1

    print(
        "OpenAPI validation passed: "
        f"{len(schema.get('paths', {}))} paths, "
        f"{len(schema.get('components', {}).get('schemas', {}))} component schemas"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
