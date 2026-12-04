import logging
import time
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.cache import AudioCache
from app.config import Settings
from app.db import Database
from app.errors import APIError
from app.gemini_client import GeminiTTSClient
from app.ratelimit import SlidingWindowLimiter
from app.routers import admin, auth, public, script, tts

log = logging.getLogger("app")
ROOT = Path(__file__).resolve().parent.parent
WEB_DIST = ROOT / "web" / "dist"
CSP = (
    "default-src 'self'; "
    "img-src 'self' data:; "
    "media-src 'self' blob:; "
    "style-src 'self' 'unsafe-inline'; "
    "script-src 'self'; "
    "font-src 'self' data:; "
    "connect-src 'self' blob:; "
    "worker-src 'self' blob:; "
    "base-uri 'self'; "
    "frame-ancestors 'none'"
)


def setup_logging(settings: Settings) -> None:
    level = getattr(logging, settings.log_level.upper(), logging.INFO)
    logging.basicConfig(level=level, format="%(message)s")
    log.setLevel(level)


def create_app(
    settings: Settings | None = None,
    tts_client: GeminiTTSClient | None = None,
) -> FastAPI:
    settings = settings or Settings()
    setup_logging(settings)
    app = FastAPI(
        title="Gemini TTS Studio",
        version="0.1.0",
        docs_url="/api/docs",
        redoc_url=None,
        openapi_url="/api/openapi.json",
    )
    app.state.settings = settings
    app.state.db = Database(settings.database_path)
    app.state.limiter = SlidingWindowLimiter()
    app.state.cache = AudioCache(
        settings.cache_dir,
        settings.cache_max_mb,
        settings.cache_ttl_days,
        settings.cache_enabled,
    )
    app.state.tts = tts_client or GeminiTTSClient(settings)
    app.state.gemini_queue = app.state.tts.queue

    if settings.cors_list():
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors_list(),
            allow_credentials=True,
            allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
            allow_headers=["Authorization", "Content-Type", "X-API-Key", "X-Admin-Secret"],
        )

    @app.middleware("http")
    async def shield(request: Request, call_next):
        started = time.perf_counter()
        try:
            response = await call_next(request)
        except APIError:
            raise
        except Exception:
            log.exception("unhandled path=%s", request.url.path)
            response = JSONResponse(
                status_code=500,
                content={"error": {"code": "internal_error", "message": "Terjadi kesalahan di server."}},
            )
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Content-Security-Policy"] = CSP
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Frame-Options"] = "DENY"
        elapsed = int((time.perf_counter() - started) * 1000)
        prefix = getattr(request.state, "key_prefix", "-")
        log.info(
            "request path=%s status=%s ms=%s key=%s",
            request.url.path,
            response.status_code,
            elapsed,
            prefix,
        )
        return response

    @app.exception_handler(APIError)
    async def api_error(_request: Request, exc: APIError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status,
            content={"error": {"code": exc.code, "message": exc.message}},
            headers=exc.headers,
        )

    @app.exception_handler(RequestValidationError)
    async def bad_body(_request: Request, _exc: RequestValidationError) -> JSONResponse:
        return JSONResponse(
            status_code=400,
            content={"error": {"code": "invalid_request", "message": "Body permintaan tidak valid."}},
        )

    app.include_router(public.router)
    app.include_router(auth.router)
    app.include_router(tts.router)
    app.include_router(script.router)
    app.include_router(admin.router)

    static_dir = ROOT / "static"
    static_dir.mkdir(parents=True, exist_ok=True)
    app.mount("/static", StaticFiles(directory=static_dir), name="static")

    @app.get("/{full_path:path}")
    def spa(full_path: str):
        if full_path.startswith("api/") or full_path == "api":
            return JSONResponse(
                status_code=404,
                content={"error": {"code": "not_found", "message": "Endpoint tidak ditemukan."}},
            )
        if full_path:
            candidate = (WEB_DIST / full_path).resolve()
            if WEB_DIST.resolve() in candidate.parents and candidate.is_file():
                return FileResponse(candidate)
        index = WEB_DIST / "index.html"
        if index.is_file():
            return FileResponse(index)
        return JSONResponse(
            status_code=404,
            content={
                "error": {
                    "code": "not_found",
                    "message": "Antarmuka belum di-build. Jalankan npm run build di folder web.",
                }
            },
        )

    return app


app = create_app()
