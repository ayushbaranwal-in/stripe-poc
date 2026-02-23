import os
import sys

import stripe
from dotenv import load_dotenv


def main() -> None:
    load_dotenv()

    secret_key = os.environ.get("STRIPE_SECRET_KEY")
    if not secret_key:
        print("Error: STRIPE_SECRET_KEY not set in environment or .env")
        sys.exit(1)

    stripe.api_key = secret_key

    basic_product = stripe.Product.create(name="Basic Plan")
    basic_price = stripe.Price.create(
        product=basic_product.id,
        unit_amount=1000,
        currency="usd",
        recurring={"interval": "month"},
    )
    print(f"Basic Plan: product={basic_product.id}  price={basic_price.id}")

    pro_product = stripe.Product.create(name="Pro Plan")
    pro_price = stripe.Price.create(
        product=pro_product.id,
        unit_amount=2500,
        currency="usd",
        recurring={"interval": "month"},
    )
    print(f"Pro Plan:   product={pro_product.id}  price={pro_price.id}")

    print("\nAdd these to your .env:")
    print(f"STRIPE_BASIC_PRICE_ID={basic_price.id}")
    print(f"STRIPE_PRO_PRICE_ID={pro_price.id}")


if __name__ == "__main__":
    main()
