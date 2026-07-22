"""FastAPI alkalmazás belépési pont."""
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from payroll_api.api.v1 import (
    auth, employees, employments, time_entries, time_off, nav, payroll_lists, onboarding,
    me, pay_runs, documents, timesheets, companies, cafeteria, wage_advance, extras,
    cockpit, bulk_import, tax_constants, calculators,
)
from payroll_api.config import get_settings
from payroll_api.core.rate_limit import (
    RateLimitExceeded, SlowAPIMiddleware, _rate_limit_exceeded_handler, limiter,
)


settings = get_settings()

try:
    import sentry_sdk
except ImportError:  # opcionális függőség helyi dev/test környezetben
    sentry_sdk = None

if sentry_sdk and os.environ.get("SENTRY_DSN"):
    sentry_sdk.init(
        dsn=os.environ["SENTRY_DSN"],
        environment=os.environ.get("ENVIRONMENT", settings.environment),
    )


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """App lifecycle hook — ide jön majd background worker init, cache warmup, stb."""
    yield


app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
    description="Magyar bérszámfejtő & munkaerő-nyilvántartó SaaS REST API",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

if getattr(limiter, "enabled", False):
    app.state.limiter = limiter
    if SlowAPIMiddleware is not None:
        app.add_middleware(SlowAPIMiddleware)
    if RateLimitExceeded is not None and _rate_limit_exceeded_handler is not None:
        app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)



@app.get("/healthz", tags=["meta"])
async def healthz() -> dict:
    """Kubernetes/load-balancer health check."""
    return {"status": "ok", "version": app.version, "env": settings.environment}


# v1 router-ek
app.include_router(auth.router, prefix="/v1")
app.include_router(employees.router, prefix="/v1")
app.include_router(employments.router)
app.include_router(time_entries.router, prefix="/v1")
app.include_router(time_off.router, prefix="/v1")
app.include_router(nav.router, prefix="/v1")
app.include_router(payroll_lists.router)
app.include_router(onboarding.router)
app.include_router(me.router)
app.include_router(pay_runs.router)
app.include_router(documents.router)
app.include_router(timesheets.router)
app.include_router(companies.router)
app.include_router(cafeteria.router)
app.include_router(wage_advance.router)
app.include_router(extras.work_locations_router)
app.include_router(extras.rota_router)
app.include_router(extras.consolidation_router)
app.include_router(cockpit.router)
app.include_router(bulk_import.router)
app.include_router(tax_constants.router)
app.include_router(calculators.router)
