import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

from FastAPI_WebAuth.Routes.config import limiter
from FastAPI_WebAuth.Routes.web.Web_routes import WEBrouter
from FastAPI_WebAuth.Routes.app_routes.Whatsapp_configs import APP_ROUTER

from FastAPI_WebAuth.AI_AI_AI_AI_AI_AI.embeddings import current_engine
from FastAPI_WebAuth.AI_AI_AI_AI_AI_AI.WhatsappAi import llm_ready
from FastAPI_WebAuth.Common_configs import CORS_ORIGINS
from FastAPI_WebAuth.db.web_db import init_db, ping_db


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        await init_db()
    except Exception as e:
        # Don't crash startup if DB is not ready yet; log and continue
        print(f"[startup] init_db skipped/failed: {e}")
    yield


app = FastAPI(lifespan=lifespan)
app.include_router(WEBrouter)
app.include_router(APP_ROUTER)
app.state.limiter = limiter
app.add_exception_handler(
    RateLimitExceeded,
    _rate_limit_exceeded_handler,  # type: ignore[arg-type]
)

@app.get("/health")
async def health():
    """Used by the launcher and by you: is the API up, is the database reachable, is an LLM key set?"""
    try:
        database = await asyncio.wait_for(ping_db(), timeout=3)
    except Exception:  # noqa: BLE001 - a dead database must not make the health check itself fail
        database = False
    return {
        "ok": True,
        "database": database,
        "llm": llm_ready(),
        "embeddings": current_engine(),
    }


app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_methods=["*"],
    allow_headers=["*"],
    allow_credentials=True,
)
