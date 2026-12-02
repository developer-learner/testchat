"""
Oracle for GET /api/v1/models (the picker's model list).

v129 (loader retirement): the script-model load/unload routes, their nemotron
aliases and the catalog route are gone — Vortex owns model lifecycle. Their
removal is pinned in tests/test_loader_retired.py; this file keeps only the
LM Studio list behavior. Observes ONLY the locked surface (src.main:app,
src.services.models, GET /api/v1/models).
"""

from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from src.main import app
import src.services.models as models_mod


@pytest.fixture
def client():
    return TestClient(app)


# ---------------------------------------------------------------------------
# AC-1 / AC-2 / AC-3: GET /api/v1/models
# ---------------------------------------------------------------------------

def test_list_models_includes_lmstudio_loaded_instances(client, monkeypatch):
    fake_response = MagicMock()
    fake_response.status_code = 200
    fake_response.json.return_value = {
        "models": [
            {"key": "qwen/qwen3.6-27b", "loaded_instances": [{"id": "i1"}]},
            {"key": "qwen3.5-122b-a10b", "loaded_instances": []},
        ]
    }
    def fake_get(url, *args, **kwargs):
        # Scoped: only model-list endpoints (LM Studio /api/v1/models,
        # OpenAI-style /v1/models) answer; anything else is a 404.
        if url.endswith("/v1/models"):
            return fake_response
        missing = MagicMock()
        missing.status_code = 404
        return missing

    monkeypatch.setattr(models_mod.httpx, "get", fake_get)

    resp = client.get("/api/v1/models")

    assert resp.status_code == 200
    ids = {(m["id"], m["source"]) for m in resp.json()["models"]}
    assert ("qwen/qwen3.6-27b", "lmstudio") in ids
    assert ("qwen3.5-122b-a10b", "lmstudio") not in ids


def test_list_models_degrades_when_lmstudio_unreachable(client, monkeypatch):
    def _raise(*args, **kwargs):
        raise models_mod.httpx.ConnectError("connection refused")

    monkeypatch.setattr(models_mod.httpx, "get", _raise)

    resp = client.get("/api/v1/models")

    assert resp.status_code == 200
    assert resp.json()["models"] == []
