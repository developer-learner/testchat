import logging
from typing import Literal, Optional

from fastapi import APIRouter
from pydantic import BaseModel

from src.services.models import context_limits, list_models, router_status

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1")


class ModelInfo(BaseModel):
    id: str
    source: Literal["lmstudio", "router"]
    identity: Optional[str] = None
    display_name: Optional[str] = None
    quant: Optional[str] = None
    engine: Optional[str] = None
    runtime: Optional[str] = None


class RouterStatus(BaseModel):
    configured: bool
    reachable: bool


class ModelsListResponse(BaseModel):
    models: list[ModelInfo]
    router: RouterStatus


# This list endpoint runs blocking probes (list_models hits LM Studio and the
# Vortex ready set with httpx timeouts). As plain `def` FastAPI runs it in the
# threadpool, off the event loop, so a slow probe never stalls other requests.
@router.get("/models")
def get_models() -> ModelsListResponse:
    return ModelsListResponse(
        models=[ModelInfo(**m) for m in list_models()],
        router=RouterStatus(**router_status()),
    )


class ContextSizesResponse(BaseModel):
    sizes: dict[str, int]


# Apart from the list: Vortex answers one request at a time, so asking for the
# sizes there would double the wait for the picker.
@router.get("/context-sizes")
def get_context_sizes() -> ContextSizesResponse:
    return ContextSizesResponse(sizes=context_limits())
