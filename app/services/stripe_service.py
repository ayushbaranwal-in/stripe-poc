import stripe


class StripeService:
    def __init__(self, secret_key: str, webhook_secret: str) -> None:
        self._secret_key = secret_key
        self._webhook_secret = webhook_secret

    def create_checkout_session(
        self,
        price_id: str,
        success_url: str,
        cancel_url: str,
    ) -> stripe.checkout.Session:
        price = stripe.Price.retrieve(price_id, api_key=self._secret_key)
        is_metered = (
            price.get("recurring", {}) or {}
        ).get("usage_type") == "metered"

        line_item: dict = {"price": price_id}
        if not is_metered:
            line_item["quantity"] = 1

        return stripe.checkout.Session.create(
            mode="subscription",
            line_items=[line_item],
            success_url=success_url,
            cancel_url=cancel_url,
            api_key=self._secret_key,
        )

    def create_portal_session(
        self,
        customer_id: str,
        return_url: str,
    ) -> stripe.billing_portal.Session:
        return stripe.billing_portal.Session.create(
            customer=customer_id,
            return_url=return_url,
            api_key=self._secret_key,
        )

    def construct_webhook_event(
        self,
        payload: bytes,
        sig_header: str,
    ) -> stripe.Event:
        return stripe.Webhook.construct_event(
            payload,
            sig_header,
            self._webhook_secret,
        )

    def retrieve_checkout_session(
        self, session_id: str
    ) -> stripe.checkout.Session:
        return stripe.checkout.Session.retrieve(
            session_id,
            api_key=self._secret_key,
            expand=["subscription"],
        )

    def retrieve_subscription(
        self, subscription_id: str
    ) -> stripe.Subscription:
        return stripe.Subscription.retrieve(
            subscription_id,
            api_key=self._secret_key,
        )

    def report_meter_event(
        self,
        customer_id: str,
        event_name: str,
        value: int = 1,
    ) -> None:
        stripe.billing.MeterEvent.create(
            event_name=event_name,
            payload={
                "stripe_customer_id": customer_id,
                "value": str(value),
            },
            api_key=self._secret_key,
        )
