# Feast Republic backend

Django REST API for the Feast Republic Nigerian food ordering website. The frontend remains in `/Users/Jerry/Feast`; this backend remains in `/Users/Jerry/Documents/Backend Project Folders/Feast Republic Backend sys`.

## Run locally

```sh
cd "<backend-folder>"
python3 -m venv .venv
source .venv/bin/activate
cp .env.example .env
python -m pip install -r requirements.txt
# Fill in your private .env before running migrations.
python manage.py migrate
python manage.py seed_restaurant
python manage.py runserver
```

Start the frontend in another terminal with `cd /Users/Jerry/Feast` and `npm run dev`. Its `.env.local` selects API mode and `/api/v1`; Vite proxies API requests to Django on port 8000. Open `http://localhost:5173` consistently so cookies share the same hostname.

## Administrator

Prepare your administrator account, then choose its password privately in Terminal:

```sh
python manage.py prepare_admin owner@example.com
python manage.py set_admin_password owner@example.com
```

Then sign in at `http://localhost:5173/admin/login`. The password prompt hides what you type. Do not put passwords in source files or chat.

## Structure and Django concepts

- `config/`: settings and route registration, similar to Express application configuration.
- `apps/*/models.py`: relational database tables and constraints. Django migrations version their schema changes.
- `serializers.py`: validate incoming fields and shape JSON responses.
- `views.py`: HTTP controllers and permission boundaries.
- `services.py`: reusable pricing, checkout, payment and operational rules.
- `common/`: cookie authentication, permissions, exceptions, pagination, schema annotations and shared money/phone validation.
- `tests/`: isolated automated tests using SQLite and mocked payment calls; they never charge a card.

Accounts, menu/options, cart, orders, payments/refunds, delivery, promotions, notifications, reports and restaurant configuration each have their own module. Money uses decimal fields and order items retain historical snapshots.

## Dependencies

Django provides models, migrations, password hashing and administration. Django REST Framework handles API validation and controllers; Simple JWT issues HttpOnly authentication cookies. CORS headers and CSRF protect browser requests. Psycopg and dj-database-url connect to Supabase PostgreSQL. HTTPX calls Paystack and Supabase Storage; Pillow validates and re-encodes image uploads. ReportLab generates receipts; drf-spectacular generates OpenAPI. Pytest verifies the business and permission rules. Gunicorn and WhiteNoise support a later production deployment.

## Environment

Keep backend secrets in this folder's `.env`, never in frontend `VITE_` variables. `.env.example` documents placeholders. Existing `VITE_SUPABASE_URL` and `SUPABASE_SECRET_KEY` aliases are accepted on the backend, but new configuration should use `SUPABASE_URL` and `SUPABASE_SECRET_KEY`.

Use the Supabase transaction pooler on port 6543, SSL, disabled prepared statements and server-side cursors. Development connections close after requests to avoid exhausting the free session pool. Migrations enable row-level security and revoke public API-role access on Django application/authentication tables; Django accesses them through its server database role. Supabase Storage uses the dedicated public `meal-images` bucket; only the backend holds its server key. No Cloudinary account is required.

The local email backend writes emails to the server console. Real email delivery requires SMTP credentials and a verified sender. Never share console password reset links or logs. Production requires DEBUG=False, a strong secret, exact HTTPS origins, secure cookies, deployment-specific routing and a shared throttle cache across worker processes. Local in-memory throttling is not a distributed rate limiter.

## Payments and refunds

Only Paystack test keys are authorized. The backend checks reference, integer-kobo amount, currency and provider status before marking an order paid. Repeated verification/webhooks do not repeat fulfilment. A refund review creates a record; the separate administrator confirmation submits it to Paystack. Refund completion requires verified provider confirmation. Ambiguous refund timeouts enter RECONCILE and cannot be blindly resubmitted.

Configure Paystack's webhook to the eventual public HTTPS `/api/v1/payments/webhook/` endpoint. Localhost cannot receive gateway callbacks without an explicitly configured development tunnel. Legacy HMAC signatures are supported; modern signatures require the corresponding webhook signing secret. Provider calls are mocked in automated tests; a real test-card success and publicly delivered webhook remain separate acceptance checks.

## Maintenance

```sh
python manage.py process_outbox
python manage.py reconcile_payments
python manage.py expire_orders
python manage.py flushexpiredtokens
python manage.py collectstatic --noinput
```

Run these periodically through the deployment scheduler. Outbox delivery retries failed emails; reconciliation verifies pending attempts/events; expiry cancels abandoned unpaid orders and releases promotion reservations. Expired token cleanup is supplied by Simple JWT.

## Verification and API documentation

```sh
pytest -q
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py spectacular --file openapi.yaml --validate
```

Authenticated restaurant administrators can view `/api/v1/docs/` and `/api/v1/schema/`. Do not delete migrations, reset the database, enable live payments or deploy publicly without authorization.

## GitHub contents

Commit Python source, migrations, tests, management seed data, documentation, `requirements.txt`, `pytest.ini` and `.env.example`. Migrations and empty Python package `__init__.py` files are required; do not remove them as cleanup.

Keep `.env`, `.venv`, SQLite databases, uploaded media, generated `staticfiles`, logs and tool caches local. `.gitignore` excludes them. The existing local SQLite file is preserved as data; the configured application uses Supabase PostgreSQL. Do not commit database dumps or private keys.

This is a Python backend: it does not require npm, a JavaScript Supabase client or `node_modules`. Supabase database access uses Django/Psycopg and storage requests use the Python service.

## Render deployment

Render sets RENDER=true and RENDER_EXTERNAL_HOSTNAME. The application automatically allows that platform hostname and disables public Django debug pages on Render, even if DJANGO_DEBUG was accidentally enabled. Supply a strong DJANGO_SECRET_KEY, the existing Supabase DATABASE_URL, Supabase Storage server credentials, FRONTEND_URL=https://feast-republic.vercel.app and matching CORS_ALLOWED_ORIGINS/CSRF_TRUSTED_ORIGINS. Custom backend domains can be added through DJANGO_ALLOWED_HOSTS. The frontend proxies /api to this service so browser cookies remain on the frontend origin; keep COOKIE_SAMESITE=Lax. Use Gunicorn, collect static files, and apply reviewed migrations.


## Active order tracking

`GET /api/v1/orders/active/` provides paginated private tracking summaries for the
signed-in customer and/or guest orders belonging to the current browser session.
It excludes delivered, cancelled, rejected and expired unpaid orders. Existing
secure `/api/v1/tracking/<token>/` links remain usable for historical orders.
No schema migration or additional environment variables are required.
