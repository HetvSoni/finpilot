from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.api import accounts, assistant, auth, budgets, credit, debts, export, goals, overview, plaid, transactions, users
from app.core.config import PROJECT_DIR, get_settings
from app.database.session import SessionLocal, init_db

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("finpilot")
settings = get_settings()


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    if settings.seed_demo_on_startup:
        from seed.demo_data import ensure_admin_user, ensure_demo_user

        with SessionLocal() as db:
            created = ensure_demo_user(db)
            admin_created = ensure_admin_user(db)
            db.commit()
        if created:
            logger.info("Demo account created (%s). All demo data is fictional.", settings.demo_email)
        if admin_created:
            logger.info("Local admin account created (%s).", settings.admin_email)
    yield


app = FastAPI(
    title="FinPilot API",
    version="1.0.0",
    description=(
        "AI-powered personal financial management — local demo API.\n\n"
        "**All financial data is simulated or manually entered.** No real banks, payment processors or paid AI "
        "services are used. Use *Authorize* with the demo credentials from the README to try endpoints."
    ),
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization"],
)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "same-origin")
    if request.url.path.startswith("/api/"):
        response.headers.setdefault("Cache-Control", "no-store")
    return response


@app.exception_handler(Exception)
async def unhandled_error(request: Request, exc: Exception):
    # Log the error type and route only — never request bodies or financial values.
    logger.error("Unhandled %s on %s %s", type(exc).__name__, request.method, request.url.path)
    return JSONResponse(status_code=500, content={"detail": "Something went wrong on our side. Please try again."})


for r in (auth.router, users.router, accounts.router, transactions.router, budgets.router, credit.router,
          debts.router, goals.router, overview.dashboard_router, overview.health_router,
          overview.notifications_router, overview.reminders_router, assistant.router,
          export.router, export.admin_router, plaid.router):
    app.include_router(r)


@app.get("/api/health", tags=["System"])
def api_health():
    return {"status": "ok", "environment": settings.environment, "data": "simulated"}


# --------------------------------------------------------------------------- single-service deployment
# When the React app has been built (frontend/dist), serve it from FastAPI so the whole product runs as one
# web service on one origin (the session cookie then works without any cross-site configuration).
FRONTEND_DIST = PROJECT_DIR / "frontend" / "dist"

if FRONTEND_DIST.is_dir():
    app.mount("/assets", StaticFiles(directory=FRONTEND_DIST / "assets"), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def serve_spa(full_path: str):
        if full_path.startswith("api/"):
            return JSONResponse(status_code=404, content={"detail": "Not Found"})
        candidate = (FRONTEND_DIST / full_path).resolve()
        if full_path and candidate.is_file() and FRONTEND_DIST.resolve() in candidate.parents:
            return FileResponse(candidate)
        return FileResponse(FRONTEND_DIST / "index.html")  # client-side routes (/dashboard, /budgets, ...)
