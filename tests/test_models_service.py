"""
Oracle for src.services.models:list_models — LM Studio discovery.

v129 (loader retirement): the script-model registry, load/unload and the
nemotron helpers are gone — Vortex owns model lifecycle. Router discovery is
pinned in tests/test_router_route.py; the retirement itself in
tests/test_loader_retired.py.
"""

from unittest.mock import MagicMock

import src.services.models as models_mod


# ---------------------------------------------------------------------------
# list_models()
# ---------------------------------------------------------------------------

def test_list_models_includes_lmstudio_loaded_instances(monkeypatch):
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

    result = models_mod.list_models()

    ids = {(m["id"], m["source"]) for m in result}
    assert ("qwen/qwen3.6-27b", "lmstudio") in ids
    assert ("qwen3.5-122b-a10b", "lmstudio") not in ids


def test_list_models_returns_empty_on_exception(monkeypatch):
    def _raise(*args, **kwargs):
        raise models_mod.httpx.ConnectError("connection refused")

    monkeypatch.setattr(models_mod.httpx, "get", _raise)

    assert models_mod.list_models() == []


def test_list_models_returns_empty_on_non_2xx(monkeypatch):
    fake_response = MagicMock()
    fake_response.status_code = 503
    fake_response.json.return_value = {"error": "unavailable"}
    def fake_get(url, *args, **kwargs):
        # Scoped: only model-list endpoints (LM Studio /api/v1/models,
        # OpenAI-style /v1/models) answer; anything else is a 404.
        if url.endswith("/v1/models"):
            return fake_response
        missing = MagicMock()
        missing.status_code = 404
        return missing

    monkeypatch.setattr(models_mod.httpx, "get", fake_get)

    assert models_mod.list_models() == []
