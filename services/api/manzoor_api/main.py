"""FastAPI entry point: the JSON API and the static demo page.

Start it with:  python tools/serve.py   (binds 127.0.0.1 only)
"""

from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from manzoor_api.web import MAX_AUDIO_BYTES, ManzoorError, router

STATIC_DIR = Path(__file__).resolve().parent / "static"
# Own scripts only; Google Fonts for type; audio from the page itself or blob: URLs it made
# from the API's speech. Nothing else may load or be called.
CSP = (
    "default-src 'self'; script-src 'self'; connect-src 'self'; img-src 'self' data:; "
    "media-src 'self' blob:; "
    "style-src 'self' https://fonts.googleapis.com; font-src https://fonts.gstatic.com; "
    "frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
)

# A voice answer is at most 2 MB of audio plus a little multipart framing. Anything declared
# larger is refused before the body is read.
MAX_VOICE_BODY = MAX_AUDIO_BYTES + 64 * 1024

app = FastAPI(title="Manzoor API", docs_url=None, redoc_url=None, openapi_url=None)
app.include_router(router)


@app.exception_handler(ManzoorError)
async def manzoor_error(request: Request, exc: ManzoorError) -> JSONResponse:
    """Our own errors carry "source": "manzoor"; anything else is unexpected to the page."""
    return JSONResponse(
        {"detail": exc.detail, "source": "manzoor"},
        status_code=exc.status_code,
        headers=exc.headers,
    )


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request) if _size_ok(request) else _too_large()
    response.headers.setdefault("Content-Security-Policy", CSP)  # unless a route set its own
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Cache-Control"] = "no-store"
    return response


def _size_ok(request: Request) -> bool:
    if not request.url.path.endswith("/voice-answer"):
        return True
    declared = request.headers.get("content-length", "")
    return not (declared.isdigit() and int(declared) > MAX_VOICE_BODY)


def _too_large() -> JSONResponse:
    return JSONResponse(
        {"detail": "The recording is too large: at most 2 MB.", "source": "manzoor"},
        status_code=413,
    )


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="static")  # after the API
