import json
import logging
import re
import time
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.cache import AudioCache
from app.config import Settings, load_settings
from app.db import Database
from app.errors import APIError
from app.gemini_client import GeminiTTSClient
from app.modes import ModeStore
from app.normalizer.lexicon import DEFAULT_DIR, Lexicon
from app.presets import load_presets
from app.ratelimit import RateLimiter
from app.routers import admin, public, script, tts
from app.script_helper import ScriptHelper
from app.tts_service import TTSService

ROOT = Path(__file__).resolve().parents[1]
_SECRET = re.compile(r"(gtts_[A-Za-z0-9]+|AIza[0-9A-Za-z_\-]{20,})")


class UTF8JSONResponse(JSONResponse):
    def render(self, content) -> bytes:
        return json.dumps(content, ensure_ascii=False).encode("utf-8")


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "ts": self.formatTime(record, "%Y-%m-%dT%H:%M:%S"),
            "level": record.levelname,
            "message": _SECRET.sub("[redacted]", record.getMessage()),
        }
        extra = getattr(record, "extra_data", None)
        if isinstance(extra, dict):
            payload.update(extra)
        return json.dumps(payload, ensure_ascii=False)


def configure_logging(level: str) -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(level.upper())


def create_app(settings: Settings | None = None, gemini: GeminiTTSClient | None = None) -> FastAPI:
    settings = settings or load_settings()
    configure_logging(settings.log_level)
    app = FastAPI(title="Studio Suara", version="0.1.0", default_response_class=UTF8JSONResponse)
    db = Database(settings.database_path)
    presets = load_presets()
    modes = ModeStore(db)
    lexicon = Lexicon(db, DEFAULT_DIR)
    cache = AudioCache(settings)
    client = gemini or GeminiTTSClient(settings)
    limiter = RateLimiter()
    service = TTSService(settings, db, presets, modes, lexicon, cache, client, limiter)
    app.state.settings = settings
    app.state.db = db
    app.state.presets = presets
    app.state.modes = modes
    app.state.lexicon = lexicon
    app.state.cache = cache
    app.state.gemini = client
    app.state.limiter = limiter
    app.state.tts = service
    app.state.script_helper = ScriptHelper(settings)

    if settings.cors_origin_list:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors_origin_list,
            allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
            allow_headers=["Authorization", "Content-Type", "X-API-Key", "X-Admin-Secret"],
        )

    @app.middleware("http")
    async def security_and_log(request: Request, call_next):
        started = time.perf_counter()
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data:; font-src 'self'; media-src 'self' blob: data:; "
            "connect-src 'self'; base-uri 'self'; frame-ancestors 'none'"
        )
        elapsed = int((time.perf_counter() - started) * 1000)
        logging.getLogger("studio").info(
            "request",
            extra={
                "extra_data": {
                    "method": request.method,
                    "path": request.url.path,
                    "status": response.status_code,
                    "latency_ms": elapsed,
                    "key_prefix": getattr(request.state, "key_prefix", None),
                }
            },
        )
        return response

    @app.exception_handler(APIError)
    async def api_error(_request: Request, exc: APIError):
        return JSONResponse(
            status_code=exc.status,
            content={"error": {"code": exc.code, "message": exc.message}},
            headers=exc.headers,
        )

    @app.exception_handler(RequestValidationError)
    async def validation_error(_request: Request, _exc: RequestValidationError):
        return JSONResponse(
            status_code=400,
            content={"error": {"code": "invalid_request", "message": "Permintaan tidak valid."}},
        )

    @app.exception_handler(Exception)
    async def unhandled(_request: Request, exc: Exception):
        if isinstance(exc, HTTPException):
            detail = exc.detail if isinstance(exc.detail, str) else "Permintaan tidak valid."
            return JSONResponse(
                status_code=exc.status_code,
                content={"error": {"code": "invalid_request", "message": detail}},
            )
        logging.getLogger("studio").exception("unhandled")
        return JSONResponse(
            status_code=500,
            content={"error": {"code": "internal_error", "message": "Terjadi kesalahan di server."}},
        )

    app.include_router(public.router)
    app.include_router(tts.router)
    app.include_router(script.router)
    app.include_router(admin.router)

    static_dir = ROOT / "static"
    if static_dir.is_dir():
        app.mount("/static", StaticFiles(directory=static_dir), name="static")
    dist = ROOT / "web" / "dist"
    assets = dist / "assets"
    if assets.is_dir():
        app.mount("/assets", StaticFiles(directory=assets), name="assets")

    index = dist / "index.html"

    def _page():
        if index.is_file():
            return FileResponse(index)
        return JSONResponse(
            {
                "service": "studio-suara",
                "ui": "belum dibangun",
                "health": "/api/health",
            }
        )

    @app.get("/")
    def studio_page():
        return _page()

    @app.get("/admin")
    def admin_page():
        return _page()

    @app.get("/panduan")
    def guide_page():
        return _page()

    return app


def main() -> None:
    import uvicorn

    settings = load_settings()
    uvicorn.run(
        "app.main:create_app",
        factory=True,
        host="0.0.0.0",
        port=settings.port,
        log_level=settings.log_level.lower(),
    )


if __name__ == "__main__":
    main()
