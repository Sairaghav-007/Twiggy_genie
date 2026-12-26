"""Twiggy Genie FastAPI application entrypoint.

Mounts:
- REST Commerce & Auth API (`/api/...`)
- Genie AI Chat API with SSE streaming (`/api/chat/...`)
- Authenticated Streamable HTTP MCP Server (`/mcp`)
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import func, select

from app.config import get_settings
from app.database import Base, SessionLocal, engine
from app.mcp_server import create_mcp_asgi_app, mcp
from app.models import Restaurant
from app.routers import auth, chat, commerce
from app.seed import seed_database

settings = get_settings()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Base.metadata.create_all(bind=engine)
    if settings.auto_seed:
        with SessionLocal() as db:
            count = db.execute(select(func.count(Restaurant.id))).scalar() or 0
            if count == 0:
                seed_database(db)

    # Start FastMCP Streamable HTTP session manager cleanly inside FastAPI lifespan
    async with mcp.session_manager.run():
        yield


app = FastAPI(
    title="Twiggy Genie API",
    description="AI-powered food ordering platform with Commerce REST API, authenticated MCP server (/mcp), and LangGraph Genie agent.",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        *(settings.cors_origin_list or []),
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "https://twiggy-genie-blue-beta.vercel.app",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(commerce.router)
app.include_router(chat.router)

# Mount authenticated MCP Streamable HTTP server at /mcp
mcp_asgi = create_mcp_asgi_app()
app.mount("/mcp", mcp_asgi)


@app.middleware("http")
async def _mcp_no_trailing_slash_redirect(request, call_next):
    # Ensure external MCP clients posting to `/mcp` (no trailing slash) never hit a 307 redirect
    if request.scope.get("path") == "/mcp":
        request.scope["path"] = "/mcp/"
    return await call_next(request)


@app.get("/health", tags=["system"])
def health():
    with SessionLocal() as db:
        restaurant_count = db.execute(select(func.count(Restaurant.id))).scalar() or 0
    return {
        "status": "ok",
        "service": "twiggy-genie",
        "restaurants_seeded": restaurant_count,
        "agent_mode": "gemini" if settings.gemini_api_key.strip() else "fallback",
        "mcp_endpoint": "/mcp",
    }
