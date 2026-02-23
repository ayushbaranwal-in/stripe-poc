import logging

from fastapi import APIRouter, Form, Request
from fastapi.responses import RedirectResponse

router = APIRouter(prefix="/api/checkout", tags=["checkout"])
logger = logging.getLogger(__name__)


@router.post("/create-session")
async def create_checkout_session(
    request: Request,
    price_id: str = Form(...),
) -> RedirectResponse:
    settings = request.app.state.settings
    stripe_service = request.app.state.stripe_service

    session = stripe_service.create_checkout_session(
        price_id=price_id,
        success_url=f"{settings.base_url}/success?session_id={{CHECKOUT_SESSION_ID}}",
        cancel_url=f"{settings.base_url}/cancel",
    )

    logger.info("Created checkout session %s for price %s", session.id, price_id)
    return RedirectResponse(url=session.url, status_code=303)
