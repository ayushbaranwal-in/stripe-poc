# Stripe Subscriptions POC - Complete Guide

## What Is This?

This is a small web application that shows how to integrate **Stripe** (a payment platform) into a Python web app. It handles the full lifecycle of a subscription:

1. A customer picks a plan and pays
2. Stripe tells our server about the payment (via webhooks)
3. The customer can manage or cancel their subscription
4. Email notifications are sent on every subscription event
5. A credits-based plan lets users consume credits, tracked in PostgreSQL and billed via Stripe Meters

Think of it like building the payment part of Netflix or Spotify — users pick a plan, pay monthly, and can cancel anytime.

---

## How Does It Work? (The Big Picture)

There are **three main players**:

```
[Your Browser]  <--->  [Our FastAPI Server]  <--->  [Stripe]
                               |
                          [PostgreSQL]
```

Here's what happens step by step:

### Step 1: Customer Clicks "Subscribe"

- The customer visits our pricing page and picks a plan (Basic $10/mo, Pro $25/mo, or Credits)
- Our server asks Stripe to create a **Checkout Session**
- The customer is redirected to a **Stripe-hosted payment page** (we never touch card details!)

### Step 2: Customer Pays

- The customer enters their card details on Stripe's page
- Stripe processes the payment
- Stripe redirects the customer back to our success page
- The success page immediately fetches the subscription from Stripe and saves it to the database

### Step 3: Stripe Notifies Us (Webhooks)

- Stripe sends events to our server in the background:
  - "Checkout completed"
  - "Subscription created"
  - "Invoice paid"
- Our server receives these, verifies they really came from Stripe, saves the subscription to PostgreSQL, and sends an email notification

### Step 4: Customer Manages Subscription

- The customer visits our manage page to see their subscriptions and credit balance
- They can click "Manage" to open the **Stripe Customer Portal**
- From there they can cancel, switch plans, or update payment details
- When they make changes, Stripe sends more webhook events to our server

---

## Project Structure Explained

```
stripe-poc/
├── app/                               # All application code
│   ├── main.py                        # Starting point — sets everything up
│   ├── config.py                      # Reads settings from .env file
│   ├── db.py                          # SQLAlchemy async engine + session factory
│   ├── models.py                      # ORM models: Subscription, CreditBalance
│   ├── routers/                       # Handles different URL paths
│   │   ├── checkout.py                # Creates payment sessions
│   │   ├── webhooks.py                # Receives events from Stripe
│   │   ├── portal.py                  # Opens the customer management portal
│   │   ├── pages.py                   # Serves the HTML pages
│   │   └── credits.py                 # Credit balance + consume endpoints
│   ├── repositories/                  # Database access layer
│   │   ├── subscription_repository.py # Async CRUD for subscriptions table
│   │   └── credit_repository.py       # Atomic credit balance operations
│   ├── services/                      # Business logic
│   │   ├── stripe_service.py          # Talks to Stripe API + reports meter events
│   │   ├── email_service.py           # SMTP email notifications
│   │   └── subscription_store.py      # StoredSubscription dataclass (shared DTO)
│   └── templates/                     # HTML pages
│       ├── base.html                  # Shared layout (header, footer, nav)
│       ├── pricing.html               # Plan selection (shows Credits plan if configured)
│       ├── success.html               # "Thank you" page after payment
│       ├── cancel.html                # Page shown if user cancels checkout
│       └── manage.html                # Lists subscriptions + credit balances
├── scripts/
│   ├── create_products.py             # One-time: create Basic/Pro plans in Stripe
│   └── setup_meter_product.py         # One-time: create Meter + Credits plan in Stripe
├── docker-compose.yml                 # Runs PostgreSQL 16 + the FastAPI app
├── Dockerfile                         # Python 3.11 image for the app
├── .env                               # Secret keys (never share or commit this!)
└── pyproject.toml                     # Python project config and dependencies
```

---

## Key Concepts

### What Are Webhooks?

Webhooks are like a **doorbell**. Instead of us asking Stripe "did the payment go through?" every few seconds, Stripe **rings our doorbell** (sends an HTTP request to our server) whenever something happens.

Events we listen for:

| Event | What It Means |
|---|---|
| `checkout.session.completed` | Customer finished paying |
| `customer.subscription.created` | A new subscription was created |
| `customer.subscription.updated` | Subscription changed (plan switch, etc.) |
| `customer.subscription.deleted` | Subscription was cancelled |
| `invoice.paid` | Monthly payment succeeded; credits reset for credits-plan customers |
| `invoice.payment_failed` | Monthly payment failed (card expired, etc.) |

### Why Verify Webhook Signatures?

Anyone could send a fake request to our webhook URL pretending to be Stripe. To prevent this, every real Stripe webhook includes a **signature** — a secret code that only Stripe and our server know. We verify this signature before processing any event.

```python
event = stripe.Webhook.construct_event(
    payload,       # Raw bytes (must NOT be parsed JSON)
    sig_header,    # The signature from Stripe
    webhook_secret # Our secret key
)
```

### What Is the Customer Portal?

Instead of building our own "cancel subscription" and "update card" pages, Stripe provides a **ready-made portal**. We redirect the customer there and Stripe notifies us of changes via webhooks.

### What Are Stripe Meters?

Stripe Meters is Stripe's usage-based billing system. Instead of a flat monthly fee, you report usage events (e.g., one credit consumed) to Stripe, and Stripe tallies them up and bills the customer at the end of the billing period.

Our implementation:
- We track the credit balance in **PostgreSQL** (source of truth for enforcement)
- We report each consumption to **Stripe Meters** (source of truth for billing)
- The two stay in sync: consume in DB → report to Stripe in the same request

---

## Database Schema

Two tables are auto-created on startup.

### `subscriptions`

| Column | Type | Description |
|---|---|---|
| `subscription_id` | VARCHAR PK | Stripe subscription ID (`sub_...`) |
| `customer_id` | VARCHAR | Stripe customer ID (`cus_...`) |
| `status` | VARCHAR | `active`, `canceled`, `past_due` |
| `price_id` | VARCHAR | Stripe price ID for this subscription |
| `current_period_end` | BIGINT | Unix timestamp of period end (nullable) |
| `created_at` | TIMESTAMPTZ | Row creation time |
| `updated_at` | TIMESTAMPTZ | Last update time |

### `credit_balances`

| Column | Type | Description |
|---|---|---|
| `customer_id` | VARCHAR PK | Stripe customer ID (`cus_...`) |
| `balance` | INTEGER | Remaining credits (0 = blocked) |
| `subscription_id` | VARCHAR | Credits-plan subscription ID |
| `updated_at` | TIMESTAMPTZ | Last update time |

Credits are deducted with a `SELECT ... FOR UPDATE` row-level lock so concurrent requests cannot double-spend.

---

## Setup Guide (From Scratch)

### 1. Create a Stripe Account

- Go to https://dashboard.stripe.com/register
- Sign up (free, no credit card needed)
- You start in **Test Mode** automatically

### 2. Get Your API Keys

- In the Stripe Dashboard: **Developers → API Keys**
- Copy the **Publishable key** (`pk_test_...`) and **Secret key** (`sk_test_...`)

### 3. Enable the Customer Portal

- Go to **Settings → Customer Portal** in the Stripe Dashboard
- Turn on: Cancel subscriptions, Switch plans, Update payment method
- Click Save

### 4. Install the Stripe CLI

```bash
# Ubuntu/Debian
curl -s https://packages.stripe.com/api/security/keypair/stripe-cli-gpg/public | gpg --dearmor | sudo tee /usr/share/keyrings/stripe.gpg
echo "deb [signed-by=/usr/share/keyrings/stripe.gpg] https://packages.stripe.com/stripe-cli-debian-local stable main" | sudo tee -a /etc/apt/sources.list.d/stripe.list
sudo apt update && sudo apt install stripe
stripe login  # opens browser — click "Allow access"
```

### 5. Create Basic and Pro Plans

Add `STRIPE_SECRET_KEY` to `.env`, then:

```bash
python scripts/create_products.py
```

Copy the printed Price IDs into `.env` as `STRIPE_BASIC_PRICE_ID` and `STRIPE_PRO_PRICE_ID`.

### 6. Create the Credits Plan (Stripe Meters)

```bash
python scripts/setup_meter_product.py
```

Copy the printed values into `.env`:
```
STRIPE_CREDITS_PRICE_ID=price_xxx
STRIPE_METER_EVENT_NAME=credit_usage
```

### 7. Configure Email Notifications (Optional)

Fill in `.env` to enable. Leave blank to disable silently.

```
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USER=you@gmail.com
SMTP_PASSWORD=your-app-password    # Gmail: Settings → Security → App Passwords
NOTIFY_EMAIL=admin@yourcompany.com
```

### 8. Get the Webhook Secret

```bash
stripe listen --forward-to localhost:8000/api/webhooks/stripe
```

Copy the printed `whsec_...` value into `.env` as `STRIPE_WEBHOOK_SECRET`.

### 9. Your Final .env

```
STRIPE_SECRET_KEY=sk_test_...
STRIPE_PUBLISHABLE_KEY=pk_test_...
STRIPE_WEBHOOK_SECRET=whsec_...
STRIPE_BASIC_PRICE_ID=price_...
STRIPE_PRO_PRICE_ID=price_...
BASE_URL=http://localhost:8000
DATABASE_URL=postgresql+asyncpg://stripe:stripe@localhost:5432/stripedb

# Email (optional)
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USER=
SMTP_PASSWORD=
NOTIFY_EMAIL=

# Credits plan
STRIPE_CREDITS_PRICE_ID=price_...
STRIPE_METER_EVENT_NAME=credit_usage
CREDITS_PER_PERIOD=100
```

---

## Running the App

### With Docker Compose (recommended)

```bash
docker compose up --build
```

This starts **PostgreSQL 16** and the **FastAPI app** together. The app connects to the DB automatically.

In a second terminal, start the webhook forwarder:

```bash
stripe listen --forward-to localhost:8000/api/webhooks/stripe
```

### Without Docker (local Python)

```bash
pip install -e .
uvicorn app.main:app --reload --port 8000
```

Requires a local PostgreSQL instance running and `DATABASE_URL` pointing at it.

---

## Demo Walkthrough

### Demo 1: Subscribe to a Plan

1. Open http://localhost:8000
2. Click **Subscribe** on "Basic Plan"
3. Use test card `4242 4242 4242 4242`, any future expiry, any CVC
4. You land on the **Success Page** — the subscription is saved to the DB immediately
5. Click **Manage your subscription** — it appears in the table

### Demo 2: Credits Plan

1. Click **Subscribe** on "Credits Plan" (only visible after running `setup_meter_product.py`)
2. Complete checkout
3. Go to `/manage` — you see the subscription with **100 remaining credits**
4. Consume a credit:
   ```bash
   curl -X POST http://localhost:8000/api/credits/consume \
        -d "customer_id=cus_xxx"
   ```
5. Balance drops to 99. At 0, the API returns HTTP 402.
6. Credits reset to 100 automatically when the next monthly invoice is paid.

### Demo 3: Check Credit Balance

```bash
curl http://localhost:8000/api/credits/balance/cus_xxx
# {"customer_id": "cus_xxx", "balance": 99}
```

### Demo 4: Email Notifications

When a subscription is created, updated, or canceled — or when credits are allocated or reset — an email is sent to `NOTIFY_EMAIL`. Emails are best-effort: failures are logged but do not affect the webhook response.

### Demo 5: Manage via Customer Portal

1. On the Manage page, click the **Manage** button next to any subscription
2. You are redirected to the Stripe Customer Portal
3. Cancel the subscription — Stripe sends `customer.subscription.deleted`
4. Our webhook handler marks it as `canceled` and sends a notification email

### Demo 6: Inspect the Database Directly

```bash
psql -h localhost -p 5432 -U stripe stripedb
```

```sql
SELECT * FROM subscriptions;
SELECT * FROM credit_balances;
```

---

## How the Code Works (File by File)

### config.py — Reading Settings

All configuration comes from `.env` via `pydantic-settings`. Required fields (`stripe_secret_key`, etc.) cause the app to crash at startup if missing — fail fast is intentional. Optional fields (SMTP, credits) default to empty strings and are treated as disabled.

### db.py — Database Setup

Creates the async SQLAlchemy engine from `DATABASE_URL` and runs `Base.metadata.create_all()` on startup to ensure tables exist. No migrations — sufficient for a POC.

### models.py — ORM Models

Two SQLAlchemy models map to the two database tables. All timestamp columns use `DateTime(timezone=True)` (PostgreSQL `TIMESTAMPTZ`) to avoid timezone-naive/aware mismatches with asyncpg.

### main.py — Application Startup

The `lifespan` context manager initialises all shared state on startup:
- Builds the DB engine and runs `init_db()`
- Creates `SubscriptionRepository`, `CreditRepository`, `EmailService`, `StripeService`
- Stores everything on `app.state` for routers to access via `request.app.state`
- Disposes the DB engine cleanly on shutdown

### repositories/ — Database Access

**`SubscriptionRepository`**: `upsert` uses `INSERT ... ON CONFLICT DO UPDATE` — idempotent for webhook retries. Returns the `StoredSubscription` dataclass so the rest of the app is unaffected by the storage change.

**`CreditRepository`**: `consume` uses `SELECT ... FOR UPDATE` inside a transaction to atomically deduct one credit. Concurrent requests queue on the row lock rather than racing.

### services/email_service.py — Email Notifications

Uses Python stdlib `smtplib` (no extra dependency) via `asyncio.to_thread` so the SMTP call doesn't block the async event loop. If SMTP is not configured, all methods are no-ops. Errors during sending are caught and logged — they never propagate to the webhook response.

### routers/webhooks.py — Receiving Stripe Events

Handles all six event types. On subscription events, it also:
- Sends an email notification
- For `customer.subscription.created` on the credits plan: allocates 100 credits in the DB
- For `invoice.paid` on the credits plan: resets the balance to 100 (new billing period)

### routers/credits.py — Credit Endpoints

| Endpoint | Method | Description |
|---|---|---|
| `/api/credits/balance/{customer_id}` | GET | Returns current credit balance |
| `/api/credits/consume` | POST (form: `customer_id`) | Deducts 1 credit, reports meter event to Stripe; returns 402 if balance is 0 |

### routers/pages.py — HTML Pages

The success page retrieves the full checkout session from Stripe on load and saves the subscription to the DB immediately — so the manage page always has data regardless of webhook delivery timing. The manage page also fetches credit balances per customer to display alongside subscriptions.

### stripe_service.py — Stripe API Wrapper

Added `report_meter_event()` which calls `stripe.billing.MeterEvent.create()` to report one credit consumption to Stripe for billing purposes.

---

## Security Considerations

| Practice | Why |
|---|---|
| API keys in `.env` file | Never hardcode secrets in source code |
| `.env` in `.gitignore` | Never commit secrets to git |
| Webhook signature verification | Prevents fake webhook attacks |
| Raw bytes for signature check | Using parsed JSON breaks the signature |
| Stripe-hosted checkout | We never see or handle card numbers |
| Settings validated at startup | App fails fast if keys are missing |
| Row-level lock on credit deduction | Prevents race conditions / double-spend |
| Email failures caught silently | Notification failure never breaks the payment flow |

---

## Test Cards Reference

| Card Number | What Happens |
|---|---|
| `4242 4242 4242 4242` | Payment succeeds |
| `4000 0000 0000 0002` | Payment is declined |
| `4000 0000 0000 3220` | Requires 3D Secure authentication |

Use any future expiry date, any 3-digit CVC, and any name/address.

---

## What Would a Production App Need?

| Feature | This POC | Production |
|---|---|---|
| Data storage | PostgreSQL via SQLAlchemy async | Same, with Alembic migrations |
| User authentication | None | Login system (sessions, JWT) |
| Customer–user link | None | Map Stripe `customer_id` to your user ID |
| Webhook endpoint | Local via Stripe CLI | Public HTTPS URL registered in Stripe Dashboard |
| Error handling | Basic logging | Error tracking (Sentry, etc.) |
| Idempotency | Upsert is idempotent | Also store processed webhook event IDs to deduplicate |
| Credit enforcement | DB balance check | Same, plus server-side middleware |
| Multiple environments | Test mode only | Separate Test + Production Stripe keys |
| Email | Direct SMTP | Transactional email service (SendGrid, Postmark, etc.) |

---

## Glossary

| Term | Meaning |
|---|---|
| **Checkout Session** | A temporary payment page hosted by Stripe |
| **Customer Portal** | A Stripe-hosted page where customers manage their subscription |
| **Webhook** | An HTTP request Stripe sends to your server when something happens |
| **Webhook Secret** | A key used to verify that a webhook really came from Stripe |
| **Price ID** | A unique identifier for a specific plan/price in Stripe (e.g., `price_abc123`) |
| **Subscription** | A recurring payment agreement between a customer and your business |
| **Test Mode** | Stripe mode where no real money is charged (uses `sk_test_` keys) |
| **Idempotency** | Handling the same event multiple times without causing duplicate side effects |
| **Stripe Meters** | Stripe's usage-based billing system — you report events, Stripe bills at period end |
| **Credit Balance** | Your app's DB record of how many credits a customer has left this period |
| **TIMESTAMPTZ** | PostgreSQL timezone-aware timestamp (`TIMESTAMP WITH TIME ZONE`) |
| **asyncpg** | Fast async PostgreSQL driver used by SQLAlchemy's async engine |
