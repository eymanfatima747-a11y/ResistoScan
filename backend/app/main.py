"""ResistoScan backend.

Run from the backend folder:
    uvicorn app.main:app --reload
The API is under /api and its interactive documentation under /docs.
If the frontend has been built (frontend/dist), it is served at / as well.
"""
import logging
import os
import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import auth, config
from .api import router
from .database import SessionLocal, User, init_db
from .service import AnalysisService

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("resistoscan")


def _create_admin_from_env():
    email, password = os.environ.get("RESISTOSCAN_ADMIN_EMAIL"), os.environ.get("RESISTOSCAN_ADMIN_PASSWORD")
    if not (email and password):
        return
    with SessionLocal() as db:
        exists = db.query(User).filter(User.email == email.strip().lower()).first()
    if not exists:
        auth.register(email, password, role="admin")
        log.info("Admin account %s created", email)


def _housekeeping(svc: AnalysisService, stop: threading.Event):
    while not stop.wait(3600):                         # once an hour
        try:
            removed = svc.purge_guest_jobs()
            if removed:
                log.info("Removed %s old guest analyses", removed)
        except Exception:                              # never kill the thread
            log.exception("housekeeping failed")


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    _create_admin_from_env()
    svc = AnalysisService()
    svc.recover()
    app.state.service = svc
    threading.Thread(target=svc.warm_up, daemon=True).start()
    stop = threading.Event()
    threading.Thread(target=_housekeeping, args=(svc, stop), daemon=True).start()
    yield
    stop.set()
    svc.pool.shutdown(wait=False, cancel_futures=True)


app = FastAPI(title="ResistoScan API", version="2.0.0", lifespan=lifespan,
              description="Detects antibiotic resistance genes in bacterial DNA using CARD.")
app.add_middleware(CORSMiddleware, allow_origins=config.CORS_ORIGINS, allow_methods=["*"],
                   allow_headers=["*"])
app.include_router(router)


@app.exception_handler(ValueError)                    # includes InputError
def bad_input(request: Request, error: ValueError):
    return JSONResponse({"detail": str(error)}, status_code=400)


@app.exception_handler(PermissionError)
def not_allowed(request: Request, error: PermissionError):
    return JSONResponse({"detail": str(error)}, status_code=403)


# serve the built React app, if present ------------------------------------
if (config.FRONTEND_DIST / "index.html").exists():
    app.mount("/assets", StaticFiles(directory=config.FRONTEND_DIST / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def frontend(path: str):
        if path.startswith("api/"):
            return JSONResponse({"detail": "Not found"}, status_code=404)
        file = (config.FRONTEND_DIST / path).resolve()
        if path and file.is_file() and config.FRONTEND_DIST in file.parents:
            return FileResponse(file)
        return FileResponse(config.FRONTEND_DIST / "index.html")
