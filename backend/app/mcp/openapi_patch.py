"""
Post-processes FastAPI's auto-generated OpenAPI spec for ChatGPT Custom GPT Actions compatibility.
Applied as a startup hook — mutates the spec in place.
"""

from __future__ import annotations

import os
from typing import Any


PRODUCTION_URL = os.getenv("VOYAGER_PRODUCTION_URL", "https://api.voyager-ai.com")

# Explicit operationIds for every plan route
_OPERATION_ID_MAP: dict[str, str] = {
    ("post", "/api/v1/plans"): "createPlan",
    ("get", "/api/v1/plans/{request_id}"): "getPlanStatus",
    ("get", "/api/v1/plans/{request_id}/stream"): "streamPlan",
    ("patch", "/api/v1/plans/{request_id}/refine"): "refinePlan",
    ("post", "/api/v1/plans/{request_id}/delivery"): "requestDelivery",
    ("get", "/api/v1/plans/{request_id}/delivery/{delivery_id}"): "getDeliveryStatus",
    ("patch", "/api/v1/plans/{request_id}/constraints"): "updateConstraints",
    ("get", "/api/v1/plans/{request_id}/versions"): "listPlanVersions",
}


def _strip_nullable_anyof(schema: Any) -> Any:
    """Replace anyOf:[T, null] patterns with just T (ChatGPT compatibility)."""
    if not isinstance(schema, dict):
        return schema
    if "anyOf" in schema:
        non_null = [s for s in schema["anyOf"] if s != {"type": "null"} and s.get("type") != "null"]
        if len(non_null) == 1:
            merged = {**non_null[0]}
            # Carry over description/default if present at parent level
            for key in ("description", "default", "title"):
                if key in schema and key not in merged:
                    merged[key] = schema[key]
            return _strip_nullable_anyof(merged)
        if len(non_null) != len(schema["anyOf"]):
            cleaned = {**schema, "anyOf": non_null}
            return _strip_nullable_anyof(cleaned)
    cleaned = {}
    for k, v in schema.items():
        if isinstance(v, dict):
            cleaned[k] = _strip_nullable_anyof(v)
        elif isinstance(v, list):
            cleaned[k] = [_strip_nullable_anyof(i) for i in v]
        else:
            cleaned[k] = v
    return cleaned


def patch_openapi_schema(schema: dict) -> dict:
    """
    Mutates the FastAPI OpenAPI schema dict for ChatGPT compatibility:
    1. Adds servers block with production URL
    2. Sets explicit operationId on plan routes
    3. Strips anyOf:[T, null] → T throughout the schema
    4. Adds single-paragraph descriptions to endpoints missing them
    """
    # 1. Servers block
    schema["servers"] = [{"url": PRODUCTION_URL, "description": "Voyager AI API"}]

    # 2. OperationIds + descriptions
    for path, path_item in schema.get("paths", {}).items():
        for method, operation in path_item.items():
            if method not in ("get", "post", "put", "patch", "delete"):
                continue
            op_key = (method, path)
            if op_key in _OPERATION_ID_MAP:
                operation["operationId"] = _OPERATION_ID_MAP[op_key]

            # Add description if missing (ChatGPT uses these for action selection)
            if not operation.get("description") and operation.get("summary"):
                operation["description"] = operation["summary"]

    # 3. Strip nullable anyOf from entire schema
    schema = _strip_nullable_anyof(schema)

    # 4. Remove $defs cycles that confuse ChatGPT (keep only referenced ones)
    # FastAPI sometimes emits unreachable $defs — remove them to reduce spec size
    if "components" in schema and "schemas" in schema["components"]:
        _prune_unused_schemas(schema)

    return schema


apply_openapi_patches = patch_openapi_schema  # alias used by eval tests and FastAPI startup hook


def _prune_unused_schemas(schema: dict) -> None:
    """Remove component schemas that aren't referenced anywhere in paths."""
    import re

    import json
    try:
        paths_str = json.dumps(schema.get("paths", {}))
    except Exception:
        return

    components = schema["components"]["schemas"]
    used: set[str] = set(re.findall(r'#/components/schemas/([A-Za-z0-9_]+)', paths_str))

    # Keep transitive component references (for example HTTPValidationError -> ValidationError).
    pending = list(used)
    while pending:
        name = pending.pop()
        component = components.get(name)
        if component is None:
            continue
        try:
            component_str = json.dumps(component)
        except Exception:
            continue
        for ref in re.findall(r'#/components/schemas/([A-Za-z0-9_]+)', component_str):
            if ref not in used:
                used.add(ref)
                pending.append(ref)

    to_remove = [k for k in list(components.keys()) if k not in used]
    for k in to_remove:
        del components[k]
