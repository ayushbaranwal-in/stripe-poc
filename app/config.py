from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    model_config = {"env_file": ".env", "frozen": True}

    stripe_secret_key: str
    stripe_publishable_key: str
    stripe_webhook_secret: str
    stripe_basic_price_id: str
    stripe_pro_price_id: str
    base_url: str = "http://localhost:8000"
    database_url: str

    # Email notifications (optional — leave blank to disable)
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    notify_email: str = ""

    # Credits / Stripe Meters (set after running scripts/setup_meter_product.py)
    stripe_credits_price_id: str = ""
    stripe_meter_event_name: str = "credit_usage"
    credits_per_period: int = 100
