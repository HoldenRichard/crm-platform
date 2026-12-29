from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address

from app.settings import settings
from app.db.session import init_pool, close_pool
from app.routes.webhooks import router as webhooks_router
from app.routes.admin import router as admin_router
from app.routes.failures_ui import router as failures_ui_router
from app.routes.crm import router as crm_router


# ---------------------------------------------------------------------------
# Rate limiter — use X-Forwarded-For when available (reverse proxy aware).
# ---------------------------------------------------------------------------
limiter = Limiter(key_func=get_remote_address, headers_enabled=True)


# ---------------------------------------------------------------------------
# Lifespan: init / teardown the connection pool around the app's lifetime.
# ---------------------------------------------------------------------------
@asynccontextmanager
async def lifespan(app: FastAPI):
    init_pool()
    yield
    close_pool()


app = FastAPI(
    title="CRM Platform",
    version="0.1.0",
    lifespan=lifespan,
    # Disable OpenAPI docs in production if not needed
    # docs_url=None, redoc_url=None,
)

# Attach the limiter to app state so slowapi can find it.
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    # CSP is intentionally permissive for the /admin/ui/* HTML page;
    # tighten further if that page is removed.
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; script-src 'unsafe-inline'; style-src 'unsafe-inline'"
    )
    return response


@app.get("/health")
def health():
    return {"ok": True}


app.include_router(webhooks_router)
app.include_router(admin_router)
app.include_router(failures_ui_router)
app.include_router(crm_router)
