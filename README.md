# Legacy Orders Service (Python 3.14 + PostgreSQL)

A small Python backend used as a realistic legacy codebase for the FA Test
Harness and AWS Transform. It was written for **Python 3.8** and has been
upgraded to **Python 3.14** (CPython end of life 2030-10): dependencies raised
to releases that support 3.14 and the APIs removed in 3.12, 3.13 and 3.14
replaced. It keeps its flat module layout and `%`-style formatting. Everything
it uses is free and open source.

## What it does
- **Customers, products and orders** with full CRUD, stored in **PostgreSQL**
  (psycopg2, raw SQL, no ORM). Constraints live in the database: unique
  email/SKU, `stock >= 0`, status checks, foreign keys, `ON DELETE CASCADE`.
- **Order rules:** tier discounts (REGULAR 0%, PREMIUM 10%, VIP 20%), promo
  codes, tax on the discounted amount, stock checks, stock restored on cancel,
  and a status workflow (NEW -> PAID -> SHIPPED, or CANCELLED).
- **Promo codes** (`/promos`, `/orders/quote`): the discount is a formula such
  as `subtotal * 0.05 + 100`, evaluated safely with the `ast` module.
- **Product images** (`PUT/GET /products/<id>/image`): png, jpeg or gif, stored
  in a `bytea` column; the type is detected from the bytes.
- **CSV report** (`/reports/orders.csv?from=&to=&tz=`) and local times
  (`/orders/<id>?tz=Asia/Kolkata`).
- **Client version gate:** a request with `X-Client-Version` below
  `min_client_version` gets 426 (`/version` shows the versions).
- **Plugins** (`plugins/`, `ENABLED_PLUGINS`): modules that adjust order totals.
- **Two free external services, no API key needed:** exchange rates
  (open.er-api.com, cached in the database) and postal code lookup
  (api.zippopotam.us).

## Run it
```bash
docker compose up -d                       # free PostgreSQL 14 (or use your own server)
python3.14 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python app.py                              # http://127.0.0.1:8000
```
Settings come from `config/app.ini`, overridden by environment variables or a
`.env` file (see `.env.example`): `DATABASE_URL`, `PORT`, `TAX_RATE`,
`RATE_CACHE_MINUTES`, `ENABLED_PLUGINS`. The tables are created on first request.

## Run the tests
```bash
pip install -r requirements-dev.txt
pytest
```
The tests need the PostgreSQL **binaries** (`pg_ctl`, `initdb`) but no running
server: `pytest-postgresql` starts a throwaway server and gives every test its
own empty database. Set `PG_CTL=/path/to/pg_ctl` if it is not on your PATH.
Both external services are mocked, so the tests run offline.

See `docs/CHANGES-AND-STACK.md` for what changed and the full stack, and `docs/py38-legacy-notes.md` for which code and packages break on newer Python.
