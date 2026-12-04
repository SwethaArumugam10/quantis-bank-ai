import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from app.config.settings import settings
from app.utils.logging import setup_logging
from app.utils.errors import AppError
from app.api.v1 import trades, auth, users

setup_logging()
logger = logging.getLogger(__name__)
from app.api.v1 import trades, auth, users, documents, rag

@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Quantis Bank AI starting in %s", settings.environment)
    yield
    logger.info("Quantis Bank AI shutting down")

app = FastAPI(title=settings.app_name, lifespan=lifespan)
app.include_router(trades.router)
app.include_router(auth.router)
app.include_router(users.router)

@app.get("/health")
def health():
    return {"status": "ok", "env": settings.environment}

@app.exception_handler(AppError)
async def app_error_handler(request: Request, exc: AppError):
    headers = {"WWW-Authenticate": "Bearer"} if exc.status_code == 401 else None
    return JSONResponse(
        status_code=exc.status_code,
        content={"error": {"code": exc.code, "message": exc.message}},
        headers=headers,
    )

app.include_router(documents.router)
app.include_router(rag.router)