import logging

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from app.services.subscription_store import StoredSubscription

router = APIRouter(tags=["pages"])
templates = Jinja2Templates(directory="app/templates")
logger = logging.getLogger(__name__)


@router.get("/", response_class=HTMLResponse)
async def pricing_page(request: Request) -> HTMLResponse:
    settings = request.app.state.settings
    return templates.TemplateResponse(
        "pricing.html",
        {
            "request": request,
            "basic_price_id": settings.stripe_basic_price_id,
            "pro_price_id": settings.stripe_pro_price_id,
            "credits_price_id": settings.stripe_credits_price_id,
        },
    )


@router.get("/success", response_class=HTMLResponse)
async def success_page(request: Request) -> HTMLResponse:
    session_id = request.query_params.get("session_id", "")

    if session_id:
        stripe_service = request.app.state.stripe_service
        repo = request.app.state.subscription_store
        try:
            session = stripe_service.retrieve_checkout_session(session_id)
            sub_id = session.subscription
            if sub_id and session.customer:
                sub = stripe_service.retrieve_subscription(
                    sub_id if isinstance(sub_id, str) else sub_id.id
                )
                price_id = ""
                sub_items = sub["items"]
                if sub_items and sub_items.get("data"):
                    price_id = sub_items["data"][0]["price"]["id"]

                logger.info("Subscription keys: %s", list(sub.keys()))
                await repo.upsert(
                    StoredSubscription(
                        subscription_id=sub.id,
                        customer_id=session.customer,
                        status=sub.status,
                        price_id=price_id,
                        current_period_end=sub.get("current_period_end"),
                    )
                )
                logger.info(
                    "Saved subscription %s for customer %s via success page",
                    sub.id,
                    session.customer,
                )
        except Exception:
            logger.warning("Could not retrieve checkout session %s", session_id, exc_info=True)

    return templates.TemplateResponse(
        "success.html",
        {"request": request, "session_id": session_id},
    )


@router.get("/cancel", response_class=HTMLResponse)
async def cancel_page(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(
        "cancel.html",
        {"request": request},
    )


@router.get("/manage", response_class=HTMLResponse)
async def manage_page(request: Request) -> HTMLResponse:
    store = request.app.state.subscription_store
    credit_repo = request.app.state.credit_repo
    subscriptions = await store.all()

    credit_balances: dict[str, int | None] = {}
    for sub in subscriptions:
        credit_balances[sub.customer_id] = await credit_repo.get_balance(sub.customer_id)

    return templates.TemplateResponse(
        "manage.html",
        {
            "request": request,
            "subscriptions": subscriptions,
            "credit_balances": credit_balances,
        },
    )
