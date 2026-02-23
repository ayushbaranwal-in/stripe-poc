"""
Run this once to create the Stripe Meter, Product, and Price for the credits plan.

    python scripts/setup_meter_product.py

Copy the output values into your .env file, then restart the app.
"""

import os
import sys

import stripe
from dotenv import load_dotenv


def main() -> None:
    load_dotenv()

    secret_key = os.environ.get("STRIPE_SECRET_KEY")
    if not secret_key:
        print("Error: STRIPE_SECRET_KEY not set in .env")
        sys.exit(1)

    stripe.api_key = secret_key

    print("Creating Stripe Meter...")
    meter = stripe.billing.Meter.create(
        display_name="Credits",
        event_name="credit_usage",
        default_aggregation={"formula": "sum"},
    )
    print(f"  Meter ID:         {meter.id}")
    print(f"  Meter event name: {meter.event_name}")

    print("\nCreating Product...")
    product = stripe.Product.create(name="Credits Plan")
    print(f"  Product ID: {product.id}")

    print("\nCreating Price (metered, $0.10 per credit)...")
    price = stripe.Price.create(
        currency="usd",
        unit_amount=10,  # $0.10 per credit
        recurring={
            "interval": "month",
            "meter": meter.id,
            "usage_type": "metered",
        },
        product=product.id,
    )
    print(f"  Price ID: {price.id}")

    print("\n" + "=" * 50)
    print("Add these to your .env:")
    print("=" * 50)
    print(f"STRIPE_CREDITS_PRICE_ID={price.id}")
    print(f"STRIPE_METER_EVENT_NAME={meter.event_name}")
    print("=" * 50)
    print("\nThen restart: docker compose up --build")


if __name__ == "__main__":
    main()
