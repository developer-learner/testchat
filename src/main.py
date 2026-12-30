from pathlib import Path

from dotenv import load_dotenv
from urllib.parse import urlparse

from fastapi import FastAPI, Request, Response

from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

# Load .env BEFORE importing the routers. src/services/models.py reads
# NEMOTRON_URL / DS4_URL / DS4_0731_URL at import time (module-level), so the
# values must already be in os.environ when that import runs — calling
# load_dotenv() after the imports would be too late for those config reads.
load_dotenv()

from src.api.chat import router as chat_router  # noqa: E402
from src.api.folders import router as folders_router  # noqa: E402
from src.api.models import router as models_router  # noqa: E402
from src.api.pictures import router as pictures_router  # noqa: E402
from src.api.settings import router as settings_router  # noqa: E402
from src.api.status import router as status_router  # noqa: E402
from src.api.threads import router as threads_router  # noqa: E402

app = FastAPI()


@app.middleware("http")
async def no_stale_static(request: Request, call_next) -> Response:
    response = await call_next(request)
    if request.url.path == "/" or request.url.path.startswith("/static"):
        response.headers["Cache-Control"] = "no-cache"
    return response


@app.middleware("http")
async def same_origin_guard(request: Request, call_next) -> Response:
    if request.method in ("POST", "PUT", "DELETE", "PATCH") and request.url.path.startswith("/api/"):
        origin = request.headers.get("origin")
        if origin is not None:
            parsed = urlparse(origin)
            if parsed.scheme not in ("http", "https") or parsed.hostname not in (
                "localhost",
                "127.0.0.1",
                "testserver",
            ):
                return JSONResponse(status_code=403, content={"detail": "Forbidden"})
        elif request.headers.get("sec-fetch-site", "").lower().strip() == "cross-site":
            return JSONResponse(status_code=403, content={"detail": "Forbidden"})
    return await call_next(request)


# Local names only: otherwise a web page could point its own domain at this
# machine (DNS rebinding) and read chats and connected folders.
app.add_middleware(
    TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"]
)

app.include_router(chat_router)
app.include_router(folders_router)
app.include_router(models_router)
app.include_router(pictures_router)
app.include_router(threads_router)
app.include_router(status_router)
app.include_router(settings_router)


_INDEX = Path(__file__).parent / "static" / "index.html"


@app.get("/")
async def serve_index() -> HTMLResponse:
    return HTMLResponse(content=_INDEX.read_text())


app.mount(
    "/static",
    StaticFiles(directory=str(Path(__file__).parent / "static")),
    name="static",
)
