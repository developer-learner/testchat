"""Model discovery: the LM Studio list and the Vortex ready set.

Model lifecycle (load / unload / eviction) belongs to Vortex; testchat only
lists models that are already serving and routes chat to them (v129).
"""

import logging
import os

import httpx

logger = logging.getLogger(__name__)


def list_models() -> list[dict]:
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

    models.extend(router_models())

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


def _router_probe() -> list[str] | None:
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
    ids: list[str] = []
    for entry in data:
        if isinstance(entry, dict):
            model_id = entry.get("id")
            if isinstance(model_id, str):
                ids.append(model_id)
    return ids


def router_models() -> list[dict]:
    ids = _router_probe()
    if ids is None:
        return []
    seen: set[str] = set()
    models: list[dict] = []
    for model_id in ids:
        if model_id not in seen:
            seen.add(model_id)
            models.append({"id": model_id, "source": "router"})
    return models


def is_router_model(model_id: str) -> bool:
    ids = _router_probe()
    return ids is not None and model_id in ids


def router_status() -> dict[str, bool]:
    return {"configured": is_router_configured(), "reachable": _router_probe() is not None}
