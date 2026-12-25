"""Model discovery: the LM Studio list and the Vortex ready set.

Model lifecycle (load / unload / eviction) belongs to Vortex; testchat only
lists models that are already serving and routes chat to them (v129).
"""

import logging
import os

import httpx

logger = logging.getLogger(__name__)


def list_models() -> list[dict]:
    return _lmstudio_models() + router_models()


def models_and_router() -> tuple[list[dict], dict[str, bool]]:
    """Every model plus the router's state, from one request to Vortex.

    Vortex takes up to seconds to say what is ready, so ask it only once.
    """
    probe = _router_probe()
    status = {"configured": is_router_configured(), "reachable": probe is not None}
    return _lmstudio_models() + _router_rows(probe), status


def _lmstudio_models() -> list[dict]:
    models: list[dict] = []

    llm_endpoint = os.environ.get(
        "LLM_ENDPOINT", "http://localhost:1234/v1/chat/completions"
    )
    if llm_endpoint:
        base = llm_endpoint.removesuffix("/v1/chat/completions")
        try:
            response = httpx.get(base + "/api/v1/models", timeout=5)
            if response.status_code == 200:
                for model in response.json().get("models", []):
                    if model.get("loaded_instances"):
                        models.append({"id": model["key"], "source": "lmstudio"})
        except Exception:
            logger.exception("Failed to fetch LM Studio models")

    return models


def _router_base_url() -> str | None:
    return os.environ.get("VORTEX_URL") or None


def is_router_configured() -> bool:
    return _router_base_url() is not None


def router_chat_endpoint() -> str:
    base = _router_base_url()
    if base is None:
        return ""
    return base + "/v1/chat/completions"


def _router_probe() -> list[dict] | None:
    base = _router_base_url()
    if base is None:
        return None
    try:
        response = httpx.get(base + "/v1/models", timeout=5)
    except (httpx.HTTPError, OSError, ValueError) as exc:
        logger.warning("Router model probe failed: %s", exc)
        return None
    if response.status_code != 200:
        return None
    try:
        data = response.json().get("data", [])
    except (httpx.HTTPError, OSError, ValueError) as exc:
        logger.warning("Router model probe JSON parse failed: %s", exc)
        return None
    entries: list[dict] = []
    for entry in data:
        if isinstance(entry, dict):
            model_id = entry.get("id")
            if isinstance(model_id, str):
                result: dict = {"id": model_id}
                for key in ("identity", "display_name", "quant", "engine", "runtime"):
                    if key in entry:
                        result[key] = entry[key]
                entries.append(result)
    return entries


def router_models() -> list[dict]:
    return _router_rows(_router_probe())


def _router_rows(probe: list[dict] | None) -> list[dict]:
    if probe is None:
        return []
    seen: set[str] = set()
    models: list[dict] = []
    for entry in probe:
        model_id = entry["id"]
        if model_id not in seen:
            seen.add(model_id)
            row: dict = {"id": model_id, "source": "router"}
            for key in ("identity", "display_name", "quant", "engine", "runtime"):
                if key in entry:
                    row[key] = entry[key]
            models.append(row)
    return models


def context_limits() -> dict[str, int]:
    """The context size Vortex runs each model with; unknown ones are left out.

    Not the size a model is advertised with, which can be far larger.
    """
    base = _router_base_url()
    if base is None:
        return {}
    try:
        response = httpx.get(base + "/api/catalog", timeout=2)
        entries = response.json()["entries"] if response.status_code == 200 else []
        sizes = {entry["public_id"]: entry.get("ctx_size") for entry in entries}
    except (httpx.HTTPError, OSError, ValueError, KeyError, TypeError) as exc:
        logger.warning("Context size lookup failed: %s", exc)
        return {}
    return {
        model_id: size
        for model_id, size in sizes.items()
        if isinstance(size, int) and size > 0
    }


def is_router_model(model_id: str) -> bool:
    return any(row["id"] == model_id for row in router_models())


def router_status() -> dict[str, bool]:
    return {"configured": is_router_configured(), "reachable": _router_probe() is not None}
