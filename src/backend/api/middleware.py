"""Local origin/host policy and response security headers."""

import os
import sys
from urllib.parse import urlsplit

from fastapi import Request
from fastapi.responses import JSONResponse
from infrastructure import config
from starlette.middleware.gzip import GZipMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware


async def local_requests(request: Request, call_next):
    if request.method in ("POST", "DELETE", "PUT", "PATCH"):
        origin = request.headers.get("origin")
        if origin and urlsplit(origin).netloc != request.headers.get("host"):
            return JSONResponse(
                {
                    "detail": "Запрос разрешён только из локального интерфейса.",
                    "error_info": {"code": "local_origin_required", "parameters": {}},
                },
                status_code=403,
            )
        if request.method == "POST":
            try:
                size = int(request.headers.get("content-length", "-1"))
            except ValueError:
                return JSONResponse(
                    {
                        "detail": "Некорректный размер запроса.",
                        "error_info": {"code": "request_size_invalid", "parameters": {}},
                    },
                    status_code=400,
                )
            if size < 0:
                return JSONResponse(
                    {
                        "detail": "Для загрузки требуется Content-Length.",
                        "error_info": {"code": "content_length_required", "parameters": {}},
                    },
                    status_code=411,
                )
            if size > config.MAX_REQUEST_BYTES:
                return JSONResponse(
                    {
                        "detail": "Общий размер загрузки превышает 500 МБ.",
                        "error_info": {"code": "request_upload_limit", "parameters": {}},
                    },
                    status_code=413,
                )
    response = await call_next(request)
    if not request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-cache"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    # WKWebView enforces CSP on pywebview's eval-based native bridge.
    # Keep browser and Windows policies strict; allow this only in the local Cocoa app.
    scripts = (
        "'self' 'unsafe-eval'"
        if sys.platform == "darwin" and os.environ.get("FORMA_DESKTOP") == "1"
        else "'self'"
    )
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; img-src 'self' blob: data:; style-src 'self'; "
        f"script-src {scripts}; connect-src 'self'; frame-ancestors 'none'; "
        "base-uri 'none'; form-action 'self'"
    )
    return response


def install_middleware(application):
    application.add_middleware(GZipMiddleware, minimum_size=1024)
    application.add_middleware(
        TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "[::1]", "testserver"]
    )
    application.middleware("http")(local_requests)
