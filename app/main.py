import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from app.config.settings import settings
from app.utils.logging import setup_logging
from app.utils.errors import AppError
from app.api.v1 import trades

setup_logging()
logger = logging.getLogger(__name__)

@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Quantis Bank AI starting in %s", settings.environment)
    yield
    logger.info("Quantis Bank AI shutting down")

app = FastAPI(title=settings.app_name, lifespan=lifespan)
app.include_router(trades.router)

@app.exception_handler(AppError)
async def app_error_handler(request: Request, exc: AppError):
    return JSONResponse(
        status_code=exc.status_code,
        content={"error": {"code": exc.code, "message": exc.message}},
    )

@app.get("/health")
def health():
    return {"status": "ok", "env": settings.environment}