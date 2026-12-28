import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api import auth, chat, conversations, documents, graphs, memories
from app.config import get_settings
from app.db import init_db

settings = get_settings()

# Lightweight sliding-window rate limiter for chat & upload endpoints
_RATE_WINDOW_SECONDS = 60
_RATE_MAX_REQUESTS = 90
_rate_buckets: dict[str, deque[float]] = defaultdict(deque)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    yield


app = FastAPI(
    title=settings.app_name,
    version="1.0.0",
    description="Mnemos — Personal Knowledge Intelligence Platform API",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def rate_limit_middleware(request: Request, call_next):
    path = request.url.path
    if request.method == "POST" and (path.endswith("/chat") or path.endswith("/documents")):
        client_key = request.headers.get("authorization", request.client.host if request.client else "anon")
        now = time.monotonic()
        bucket = _rate_buckets[client_key]
        while bucket and now - bucket[0] > _RATE_WINDOW_SECONDS:
            bucket.popleft()
        if len(bucket) >= _RATE_MAX_REQUESTS:
            return JSONResponse(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                content={"detail": "Rate limit exceeded. Please wait before sending more requests."},
            )
        bucket.append(now)
    return await call_next(request)


@app.get("/health", tags=["system"])
def health_check():
    return {
        "status": "ok",
        "service": settings.app_name,
        "env": settings.app_env,
        "database": "postgresql" if settings.is_postgres else "sqlite",
        "gemini_configured": bool(settings.gemini_api_key),
    }


app.include_router(auth.router)
app.include_router(conversations.router)
app.include_router(documents.router)
app.include_router(chat.router)
app.include_router(graphs.router)
app.include_router(memories.router)
