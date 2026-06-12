"""OpenAPI/Swagger drift checks."""

from __future__ import annotations

import json
from pathlib import Path


def _normalize(spec: dict) -> dict:
    normalized = json.loads(json.dumps(spec, sort_keys=True))
    normalized.get("info", {}).pop("description", None)
    return normalized


def test_openapi_json_matches_generated_swagger(client):
    generated = client.get("/swagger.json")
    assert generated.status_code == 200

    committed = json.loads(Path("openapi.json").read_text())
    assert _normalize(committed) == _normalize(generated.get_json())
    assert committed["paths"]
