import logging

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from app.repositories.subscription_repository import SubscriptionRepository
from app.services.subscription_store import StoredSubscription

router = APIRouter(prefix="/api/webhooks", tags=["webhooks"])
logger = logging.getLogger(__name__)

HANDLED_EVENTS = {
    "checkout.session.completed",
    "customer.subscription.created",
    "customer.subscription.updated",
    "customer.subscription.deleted",
    "invoice.paid",
    "invoice.payment_failed",
}


@router.post("/stripe")
async def stripe_webhook(request: Request) -> JSONResponse:
    payload = await request.body()
    sig_header = request.headers.get("stripe-signature", "")

    stripe_service = request.app.state.stripe_service
    store: SubscriptionRepository = request.app.state.subscription_store
    credit_repo = request.app.state.credit_repo
    email_service = request.app.state.email_service
    settings = request.app.state.settings

    try:
        event = stripe_service.construct_webhook_event(payload, sig_header)
    except Exception:
        logger.warning("Webhook signature verification failed")
        return JSONResponse({"error": "Invalid signature"}, status_code=400)

    event_type: str = event["type"]
    data_object: dict = event["data"]["object"]

    logger.info("Received webhook event: %s", event_type)

    if event_type == "checkout.session.completed":
        await _handle_checkout_completed(data_object, store)
    elif event_type in {
        "customer.subscription.created",
        "customer.subscription.updated",
    }:
        await _handle_subscription_upsert(
            data_object, store, credit_repo, email_service, settings, event_type
        )
    elif event_type == "customer.subscription.deleted":
        await _handle_subscription_deleted(data_object, store, email_service)
    elif event_type == "invoice.paid":
        await _handle_invoice_paid(data_object, store, credit_repo, email_service, settings)
    elif event_type == "invoice.payment_failed":
        await _handle_invoice_payment_failed(data_object, store, email_service)
    else:
        logger.info("Unhandled event type: %s", event_type)

    return JSONResponse({"status": "ok"})


async def _handle_checkout_completed(
    session: dict, store: SubscriptionRepository
) -> None:
    subscription_id = session.get("subscription")
    customer_id = session.get("customer")
    if subscription_id and customer_id:
        await store.upsert(
            StoredSubscription(
                subscription_id=subscription_id,
                customer_id=customer_id,
                status="active",
                price_id="",
            )
        )
        logger.info(
            "Checkout completed: subscription=%s customer=%s",
            subscription_id,
            customer_id,
        )


async def _handle_subscription_upsert(
    subscription: dict,
    store: SubscriptionRepository,
    credit_repo,
    email_service,
    settings,
    event_type: str,
) -> None:
    price_id = _extract_price_id(subscription)

    await store.upsert(
        StoredSubscription(
            subscription_id=subscription["id"],
            customer_id=subscription["customer"],
            status=subscription["status"],
            price_id=price_id,
            current_period_end=subscription.get("current_period_end"),
        )
    )
    logger.info(
        "Subscription upserted: %s status=%s", subscription["id"], subscription["status"]
    )

    # Allocate credits when a new credits-plan subscription is created
    if (
        event_type == "customer.subscription.created"
        and settings.stripe_credits_price_id
        and _has_credits_price(subscription, settings.stripe_credits_price_id)
    ):
        new_balance = await credit_repo.set_credits(
            customer_id=subscription["customer"],
            subscription_id=subscription["id"],
            amount=settings.credits_per_period,
        )
        logger.info(
            "Allocated %d credits for customer %s", settings.credits_per_period, subscription["customer"]
        )
        await email_service.notify_credits_event(
            event_type="allocated",
            customer_id=subscription["customer"],
            balance=new_balance,
        )

    await email_service.notify_subscription_event(
        event_type=event_type,
        subscription_id=subscription["id"],
        customer_id=subscription["customer"],
        status=subscription["status"],
    )


async def _handle_subscription_deleted(
    subscription: dict, store: SubscriptionRepository, email_service
) -> None:
    await store.upsert(
        StoredSubscription(
            subscription_id=subscription["id"],
            customer_id=subscription["customer"],
            status="canceled",
            price_id="",
        )
    )
    logger.info("Subscription deleted: %s", subscription["id"])
    await email_service.notify_subscription_event(
        event_type="customer.subscription.deleted",
        subscription_id=subscription["id"],
        customer_id=subscription["customer"],
        status="canceled",
    )


async def _handle_invoice_paid(
    invoice: dict, store: SubscriptionRepository, credit_repo, email_service, settings
) -> None:
    subscription_id = invoice.get("subscription")
    if not subscription_id:
        return

    existing = await store.get(subscription_id)
    if existing:
        await store.upsert(
            StoredSubscription(
                subscription_id=existing.subscription_id,
                customer_id=existing.customer_id,
                status="active",
                price_id=existing.price_id,
                current_period_end=existing.current_period_end,
            )
        )

    # Reset credits at the start of each billing period for credits-plan subscribers
    if (
        settings.stripe_credits_price_id
        and _invoice_has_credits_price(invoice, settings.stripe_credits_price_id)
    ):
        customer_id = invoice.get("customer", "")
        new_balance = await credit_repo.set_credits(
            customer_id=customer_id,
            subscription_id=subscription_id,
            amount=settings.credits_per_period,
        )
        logger.info(
            "Credits reset to %d for customer %s (invoice paid)", settings.credits_per_period, customer_id
        )
        await email_service.notify_credits_event(
            event_type="reset",
            customer_id=customer_id,
            balance=new_balance,
        )
    else:
        await email_service.notify_subscription_event(
            event_type="invoice.paid",
            subscription_id=subscription_id,
            customer_id=invoice.get("customer", ""),
            status="active",
        )

    logger.info("Invoice paid for subscription: %s", subscription_id)


async def _handle_invoice_payment_failed(
    invoice: dict, store: SubscriptionRepository, email_service
) -> None:
    subscription_id = invoice.get("subscription")
    if not subscription_id:
        return

    existing = await store.get(subscription_id)
    if existing:
        await store.upsert(
            StoredSubscription(
                subscription_id=existing.subscription_id,
                customer_id=existing.customer_id,
                status="past_due",
                price_id=existing.price_id,
                current_period_end=existing.current_period_end,
            )
        )

    await email_service.notify_subscription_event(
        event_type="invoice.payment_failed",
        subscription_id=subscription_id,
        customer_id=invoice.get("customer", ""),
        status="past_due",
    )
    logger.info("Invoice payment failed for subscription: %s", subscription_id)


def _extract_price_id(subscription: dict) -> str:
    items = subscription.get("items", {}).get("data", [])
    if items:
        return items[0].get("price", {}).get("id", "")
    return ""


def _has_credits_price(subscription: dict, credits_price_id: str) -> bool:
    items = subscription.get("items", {}).get("data", [])
    return any(item.get("price", {}).get("id") == credits_price_id for item in items)


def _invoice_has_credits_price(invoice: dict, credits_price_id: str) -> bool:
    lines = invoice.get("lines", {}).get("data", [])
    return any(line.get("price", {}).get("id") == credits_price_id for line in lines)
