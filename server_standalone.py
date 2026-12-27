from pathlib import Path
import os
import sys
from urllib.parse import urlsplit

from fastapi import FastAPI, Request
from fastapi.responses import RedirectResponse, JSONResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware
from motras_experiment_gui import SerialPortManager, build_experiment_router
from motras_experiment_gui.motras_hardware import (
    make_kinetic_acquirer,
    make_spectrum_acquirer,
)

app = FastAPI(title="Smart Lab Spectrometer")
app.add_middleware(
    TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"]
)
offline = os.getenv("SMARTLAB_OFFLINE") == "1"
manager = SerialPortManager()


@app.middleware("http")
async def local_only(request: Request, call_next):
    origin = request.headers.get("origin")
    if request.method != "GET":
        if offline:
            return JSONResponse({"detail": "Read-only preview"}, 403)
        if origin and urlsplit(origin).netloc != request.headers.get("host"):
            return JSONResponse({"detail": "Use the local dashboard"}, 403)
    if request.url.path in ("/api/serial/status", "/api/serial/connect"):
        return RedirectResponse(
            request.url.path.replace("/api/serial", "/api/experiments/serial")
        )
    result = await call_next(request)
    result.headers["X-Frame-Options"] = "DENY"
    return result


@app.get("/")
def home():
    return RedirectResponse("/experiment")


@app.get("/api/offline")
def preview():
    return offline


app.include_router(
    build_experiment_router(
        storage_dir=Path(sys.executable if getattr(sys,"frozen",False) else __file__).resolve().parent / "experiments_data",
        acquire_spectrum_fn=make_spectrum_acquirer(manager),
        acquire_kinetic_fn=make_kinetic_acquirer(manager),
        serial_manager=manager,
    )
)
