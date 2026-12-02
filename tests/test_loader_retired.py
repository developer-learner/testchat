"""
Oracle for spec v129 AC-208..AC-212: the local model loader is retired.

Vortex owns model lifecycle (load / unload / RAM). Testchat keeps only model
discovery (LM Studio list + the Vortex ready set) and chat routing. Observes
ONLY contracts.entry_points (src.main:app, src.services.models module,
src.services.llm module, src.api.models:ModelInfo) and contracts.routes
(GET /api/v1/models, GET /api/v1/status, POST /api/v1/chat).

Route absence (AC-208) is read from the app's OpenAPI schema rather than by
calling the retired paths: against a pre-retirement tree a call to a load
route would spawn a real model server.
"""

from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

import src.services.llm as llm_mod
import src.services.models as models_mod
from src.api.models import ModelInfo
from src.main import app

RETIRED_PATHS = [
    "/api/v1/models/catalog",
    "/api/v1/script-models/{model_id}/load",
    "/api/v1/script-models/{model_id}/unload",
    "/api/v1/nemotron/load",
    "/api/v1/nemotron/unload",
]

RETIRED_SOURCES = ["nemotron", "deepseek-v4-flash-0731", "Flash_Q2KXL", "Flash_IQ3XXS"]

RETIRED_SYMBOLS = [
    "SCRIPT_MODELS",
    "get_script_model",
    "is_script_model_loaded",
    "load_script_model",
    "unload_script_model",
    "list_model_catalog",
    "is_nemotron_loaded",
    "load_nemotron",
    "unload_nemotron",
]


@pytest.fixture
def client():
    return TestClient(app)


# AC-208 — no lifecycle or catalog route is served.
@pytest.mark.parametrize("path", RETIRED_PATHS)
def test_retired_lifecycle_route_is_not_served(path):
    app.openapi_schema = None  # rebuild from the live route table
    served = app.openapi()["paths"]
    assert path not in served, f"{path} is still served"


# AC-209 — the model list carries only LM Studio and router sources, even
# when every probe the app might make answers 200.
def test_list_models_never_lists_a_script_model(monkeypatch):
    monkeypatch.delenv("VORTEX_URL", raising=False)
    fake = MagicMock()
    fake.status_code = 200
    fake.json.return_value = {
        "models": [{"key": "lm-a", "loaded_instances": [{"id": "i1"}]}]
    }
    def fake_get(url, *args, **kwargs):
        # Scoped: only model-list endpoints (LM Studio /api/v1/models,
        # OpenAI-style /v1/models) answer; anything else is a 404.
        if url.endswith("/v1/models"):
            return fake
        missing = MagicMock()
        missing.status_code = 404
        return missing

    monkeypatch.setattr(models_mod.httpx, "get", fake_get)

    result = models_mod.list_models()

    assert result == [{"id": "lm-a", "source": "lmstudio"}]


# AC-209 — the response schema no longer accepts script-model sources.
@pytest.mark.parametrize("source", RETIRED_SOURCES)
def test_model_info_rejects_a_script_model_source(source):
    with pytest.raises(ValidationError):
        ModelInfo(id="x", source=source)


def test_model_info_accepts_lmstudio_and_router_sources():
    assert ModelInfo(id="a", source="lmstudio").source == "lmstudio"
    assert ModelInfo(id="b", source="router").source == "router"


# AC-210 — a former script-model id gets no special routing: no pre-stream
# 422, and the request takes the default chat path.
def test_chat_with_a_former_script_model_id_takes_the_default_path(
    client, monkeypatch
):
    monkeypatch.delenv("VORTEX_URL", raising=False)
    captured = {}

    def fake_stream_reply(message, history=(), endpoint_override=None, model=None):
        captured["endpoint_override"] = endpoint_override
        captured["model"] = model
        yield ("token", "hi")
        yield ("done",)

    monkeypatch.setattr(llm_mod, "stream_reply", fake_stream_reply)

    resp = client.post("/api/v1/chat", json={"message": "hello", "model": "nemotron"})

    assert resp.status_code == 200
    assert captured["endpoint_override"] is None
    assert captured["model"] == "nemotron"


# AC-211 — the status payload carries no script-model fields.
def test_status_has_no_script_model_fields(client):
    body = client.get("/api/v1/status").json()
    for key in ("nemotron_loaded", "nemotron_rss_gb", "models", "loadable_gb"):
        assert key not in body, f"retired status field {key} is still reported"


# AC-212 — the model service exposes no process-lifecycle surface.
@pytest.mark.parametrize("name", RETIRED_SYMBOLS)
def test_model_service_has_no_lifecycle_symbol(name):
    assert not hasattr(models_mod, name), f"src.services.models.{name} still exists"
