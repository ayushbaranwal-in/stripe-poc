import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import asdict

from fastapi import FastAPI, Request

from app.config import Settings
from app.db import build_engine, build_session_factory, init_db
from app.repositories.credit_repository import CreditRepository
from app.repositories.subscription_repository import SubscriptionRepository
from app.routers import checkout, pages, portal, webhooks
from app.routers import credits as credits_router
from app.services.email_service import EmailService
from app.services.stripe_service import StripeService

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = Settings()

    engine = build_engine(settings.database_url)
    await init_db(engine)

    session_factory = build_session_factory(engine)

    app.state.settings = settings
    app.state.stripe_service = StripeService(
        secret_key=settings.stripe_secret_key,
        webhook_secret=settings.stripe_webhook_secret,
    )
    app.state.subscription_store = SubscriptionRepository(session_factory)
    app.state.credit_repo = CreditRepository(session_factory)
    app.state.email_service = EmailService(
        host=settings.smtp_host,
        port=settings.smtp_port,
        user=settings.smtp_user,
        password=settings.smtp_password,
        notify_to=settings.notify_email,
    )
    app.state.db_engine = engine

    logger.info("Stripe POC started (base_url=%s)", settings.base_url)
    yield
    await engine.dispose()
    logger.info("Stripe POC shutting down")


app = FastAPI(title="Stripe Subscriptions POC", lifespan=lifespan)

app.include_router(checkout.router)
app.include_router(webhooks.router)
app.include_router(portal.router)
app.include_router(pages.router)
app.include_router(credits_router.router)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/debug/subscriptions")
async def debug_subscriptions(request: Request) -> list[dict]:
    repo: SubscriptionRepository = request.app.state.subscription_store
    return [asdict(s) for s in await repo.all()]
