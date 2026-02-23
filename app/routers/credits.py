import logging

from fastapi import APIRouter, Form, Request
from fastapi.responses import JSONResponse

router = APIRouter(prefix="/api/credits", tags=["credits"])
logger = logging.getLogger(__name__)


@router.get("/balance/{customer_id}")
async def get_balance(request: Request, customer_id: str) -> JSONResponse:
    credit_repo = request.app.state.credit_repo
    balance = await credit_repo.get_balance(customer_id)
    if balance is None:
        return JSONResponse({"error": "No credit account found for this customer"}, status_code=404)
    return JSONResponse({"customer_id": customer_id, "balance": balance})


@router.post("/consume")
async def consume_credit(
    request: Request,
    customer_id: str = Form(...),
) -> JSONResponse:
    credit_repo = request.app.state.credit_repo
    stripe_service = request.app.state.stripe_service
    settings = request.app.state.settings

    new_balance = await credit_repo.consume(customer_id)
    if new_balance is None:
        return JSONResponse(
            {
                "error": "No credits remaining. Your credits will reset at the next billing cycle.",
                "remaining_credits": 0,
            },
            status_code=402,
        )

    if settings.stripe_credits_price_id:
        try:
            stripe_service.report_meter_event(
                customer_id=customer_id,
                event_name=settings.stripe_meter_event_name,
            )
        except Exception:
            logger.exception("Failed to report meter event for customer %s", customer_id)

    logger.info("Credit consumed for customer %s, balance=%d", customer_id, new_balance)
    return JSONResponse({"customer_id": customer_id, "remaining_credits": new_balance})
