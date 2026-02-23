import logging

from fastapi import APIRouter, Form, Request
from fastapi.responses import RedirectResponse

router = APIRouter(prefix="/api/portal", tags=["portal"])
logger = logging.getLogger(__name__)


@router.post("/create-session")
async def create_portal_session(
    request: Request,
    customer_id: str = Form(...),
) -> RedirectResponse:
    settings = request.app.state.settings
    stripe_service = request.app.state.stripe_service

    session = stripe_service.create_portal_session(
        customer_id=customer_id,
        return_url=f"{settings.base_url}/manage",
    )

    logger.info("Created portal session for customer %s", customer_id)
    return RedirectResponse(url=session.url, status_code=303)
