import os
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from sqlalchemy import text

from app.core.db import engine
from app.core.minio_client import client as minio_client
from app.core.config import settings
from app.core.redis_client import get_redis
from app.routers import auth
from app.routers.auth import get_current_user
from app.routers import pitch as pitch_router_module
from app.routers import evaluation as evaluation_router_module
from app.routers import word_practice as word_practice_router_module
from app.routers import sentence_practice as sentence_practice_router_module
from app.routers import scenario_practice as scenario_practice_router_module
from app.routers import admin as admin_router_module
from app.routers import users as users_router_module
from app.routers import asr as asr_router_module


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Start continual-learning background worker
    try:
        from workers.retraining_worker import retraining_worker
        retraining_worker.start()
    except Exception as exc:
        import logging
        logging.getLogger(__name__).warning(
            "Retraining worker failed to start: %s", exc,
        )
    yield
    # Stop on shutdown
    try:
        from workers.retraining_worker import retraining_worker
        retraining_worker.stop()
    except Exception as exc:
        import logging
        logging.getLogger(__name__).warning(
            "Retraining worker failed to stop: %s", exc,
        )


app = FastAPI(title="AI Speaking Analytics API", version="1.0.0", lifespan=lifespan)

_cors_origins_env = os.getenv("CORS_ALLOWED_ORIGINS", "").strip()
_cors_origins = (
    [o.strip() for o in _cors_origins_env.split(",") if o.strip()]
    if _cors_origins_env
    else ["http://localhost:5173", "http://127.0.0.1:5173"]
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(request, exc):
    if isinstance(exc.detail, dict) and "error" in exc.detail:
        return JSONResponse(status_code=exc.status_code, content=exc.detail)
    return JSONResponse(
        status_code=exc.status_code,
        content={"error": {"code": "HTTP_ERROR", "message": str(exc.detail)}}
    )

@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request, exc):
    return JSONResponse(
        status_code=422,
        content={"error": {"code": "VALIDATION_ERROR", "message": "Invalid request parameters"}}
    )



_scenarios_static = os.path.normpath(
    os.path.join(os.path.abspath(__file__), "..", "..", "data", "scenarios")
)
if os.path.isdir(_scenarios_static):
    app.mount("/static", StaticFiles(directory=_scenarios_static), name="static")

app.include_router(auth.router, tags=["auth"])
app.include_router(pitch_router_module.router, prefix="/api/v1/pitch", tags=["pitch"])
app.include_router(evaluation_router_module.router, prefix="/api/v1/evaluation", tags=["evaluation"])
app.include_router(word_practice_router_module.router, prefix="/api/v1/word-practice", tags=["word-practice"])
app.include_router(sentence_practice_router_module.router, prefix="/api/v1/sentence-practice", tags=["sentence-practice"])
app.include_router(scenario_practice_router_module.router, prefix="/api/v1/scenarios", tags=["scenarios"])
app.include_router(admin_router_module.router, prefix="/api/v1/admin", tags=["admin"])
app.include_router(users_router_module.router, prefix="/api/v1/users", tags=["users"])
app.include_router(asr_router_module.router, prefix="/api/v1/asr", tags=["asr"])


@app.get("/health")
async def health_check() -> dict:
    return {"status": "ok"}


@app.get("/health/deep")
async def deep_health_check(
    current_user=Depends(get_current_user),
) -> dict:
    from app.routers.auth import _is_admin
    if not _is_admin(current_user.email):
        raise StarletteHTTPException(status_code=403, detail="Admin access required")

    database_status = "ok"
    redis_status = "ok"
    minio_status = "ok"

    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except Exception:  # noqa: BLE001
        database_status = "error"

    try:
        get_redis().ping()
    except Exception:  # noqa: BLE001
        redis_status = "error"

    try:
        minio_client.bucket_exists(settings.MINIO_BUCKET)
    except Exception:  # noqa: BLE001
        minio_status = "error"

    overall = "ok" if all(v == "ok" for v in (database_status, redis_status, minio_status)) else "degraded"
    return {
        "database": database_status,
        "redis": redis_status,
        "minio": minio_status,
        "overall": overall,
    }

