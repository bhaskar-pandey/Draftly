import logging
from time import perf_counter
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import router as v1_router
from app.config import get_settings
from app.core.redis_client import close_redis

settings = get_settings()

logging.basicConfig(
    level=getattr(logging, settings.log_level.upper(), logging.INFO),
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI):
    logger.info("Application startup initiated")
    try:
        yield
    finally:
        logger.info("Application shutdown initiated")
        await close_redis()


app = FastAPI(title=settings.app_name, lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def log_http_requests(request: Request, call_next):
    start_time = perf_counter()
    logger.info("Request started method=%s path=%s", request.method, request.url.path)
    response = await call_next(request)
    duration = perf_counter() - start_time
    logger.info(
        "Request completed method=%s path=%s status_code=%s duration_seconds=%.3f",
        request.method,
        request.url.path,
        response.status_code,
        duration,
    )
    return response


@app.get("/health")
async def health() -> dict[str, str]:
    logger.info("Health check requested")
    return {"status": "ok"}


app.include_router(v1_router, prefix=settings.api_v1_prefix)
logger.info("API router registered prefix=%s", settings.api_v1_prefix)
