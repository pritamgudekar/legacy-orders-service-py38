# Legacy Orders Service (Python 3.14 + PostgreSQL): changes and stack

This folder is a copy of `legacy-orders-service` that was moved back to Python 3.8
and from SQLite to a real PostgreSQL server. It exists to be a realistic legacy
codebase: the FA Test Harness records a baseline on it, then the code is
transformed to a newer Python (3.13 or 3.14) and the same scenarios are checked
again. Nothing in the original repository was changed.

**Upgraded to Python 3.14.** The code now runs on Python 3.14 (`.python-version`,
`FROM python:3.14-slim`). The removed APIs were replaced as listed in
`docs/py38-legacy-notes.md`, and the pinned packages were raised to releases that
support 3.14 (section 2).

## 1. What changed compared with the original

| Area | Original | This version |
|---|---|---|
| Python | 3.11 (a guess, nothing pinned it) | **3.8** at first, now **3.14**, pinned by `.python-version` and `FROM python:3.14-slim` |
| Database | SQLite file (`DATABASE_PATH`) | **PostgreSQL** server through psycopg2 (`DATABASE_URL`) |
| SQL style | `?` placeholders, `INSERT OR REPLACE`, `cur.lastrowid` | `%s` placeholders, `ON CONFLICT ... DO UPDATE`, `RETURNING id` |
| Constraints | Few, mostly in application code | In the database: `UNIQUE`, `CHECK (stock >= 0)`, status `CHECK`, foreign keys, `ON DELETE CASCADE` |
| Features | Customers, products, orders, two external services | Same, plus promo codes, product images, CSV report, plugins, client-version gate, time zones |
| Settings | Environment variables only | `config/app.ini` and `.env`, overridden by environment variables |
| Tests | 19, SQLite temp file | 71 project tests plus 218 generated ones, each test in its own empty PostgreSQL database |
| Packaging | none | `Dockerfile`, `docker-compose.yml`, `runtime-contract.json`, `scripts/start.sh` |

### Behavior that differs because of PostgreSQL

- A non-numeric `?customer_id=` on `GET /orders` returns 400. SQLite returned an empty list.
- An order request with a customer or product id that is not a positive integer that fits the column returns 404 (not found), not a 500.
- A number too large for its column (for example `price_cents: 3000000000`) returns 400 through a `psycopg2.DataError` handler.
- A database that cannot be reached returns 503 through a `psycopg2.OperationalError` handler.
- Two buyers of the last unit: one gets 201, the other 409. The database `CHECK (stock >= 0)` rejects the second decrement and the order is rolled back whole.
- Timestamps (`created_at`, `updated_at`, `fetched_at`) are still ISO-8601 UTC text, as before. Money is still integer cents. Exchange rates use `DOUBLE PRECISION`.

## 2. Stack

All of it is free and open source.

### Runtime

| Component | Version | Notes |
|---|---|---|
| Python | 3.14 (`python:3.14-slim` in the image) | CPython end of life 2030-10. Was 3.8.20, end of life 2024-10 |
| Flask | 3.1.3 | Pinned (was 2.2.5, which fails on 3.14) |
| Werkzeug | 3.1.9 | Pinned (was 2.2.3) |
| requests | 2.34.2 | Exchange-rate and postal-code calls (was 2.31.0) |
| psycopg2-binary | 2.9.11 | PostgreSQL driver, `RealDictCursor` (was 2.9.9, no 3.14 wheel) |
| python-dotenv | 1.2.2 | Loads `.env` in `settings.py` (was 1.0.1) |
| gunicorn | 23.0.0 | Production server option (`python app.py` is the default) (was 21.2.0) |
| pytz | 2026.6 | `?tz=` conversion (was 2023.3.post1) |
| python-dateutil | 3.0.0 | Date parsing in the report filters (was 2.8.2) |
| six | 1.17.0 | `six.moves.urllib.parse.quote` in `uploads.py` (was 1.16.0) |
| Flask dependencies (not pinned) | Jinja2 3.1.6, MarkupSafe 3.0.4, itsdangerous 2.2.0, click 8.5.1, blinker 1.9.0 | As resolved on Python 3.14 |

### Test tooling (`requirements-dev.txt`)

| Component | Version | Notes |
|---|---|---|
| pytest | 9.0.3 | Was 7.4.4, whose assertion rewriter fails on 3.14 |
| pytest-postgresql | 8.0.0 | Starts a throwaway PostgreSQL server; pulls in psycopg 3.3.10, mirakuru 4.0.0, port-for 1.1.1 (was 5.0.0, which imports `pkg_resources`) |
| pytest-cov | 7.1.0 | coverage 7.18.0 |
| requests-mock | 1.12.1 | |

### Infrastructure

| Component | Version | Notes |
|---|---|---|
| PostgreSQL | 14 locally (Homebrew) and in `docker-compose.yml`; 17 (Debian 13 package) inside the image | The code uses nothing newer than PostgreSQL 9.5 (`ON CONFLICT`) |
| Docker base image | `python:3.14-slim` (Debian 13) | Adds `postgresql`, `postgresql-client`, `libpq5`, `gcc`, `libc6-dev` |

`gcc` was added to the image because `backports.zoneinfo` (a dependency of psycopg 3 on Python 3.8) has no aarch64 wheel. On Python 3.14 that package is not needed.

## 3. Code layout

| File | Purpose |
|---|---|
| `app.py` | Flask app, all routes, error handlers, order pricing flow (`prepare_order`) |
| `db.py` | psycopg2 helpers: `connect`, `ensure_schema`, `execute`, `fetch_one`, `fetch_all`, `row_to_dict` |
| `schema.sql` | PostgreSQL schema, applied with `CREATE ... IF NOT EXISTS` on every connect |
| `pricing.py` | Tier discounts, promo discount, tax, status transitions, money formatting |
| `services.py` | Exchange-rate (open.er-api.com) and postal-code (api.zippopotam.us) clients |
| `settings.py` | INI plus environment settings |
| `versioning.py` | Client-version comparison (`X-Client-Version`) |
| `plugins.py`, `plugins/` | Plugin loader and two plugins: `rounding`, `handling_fee` |
| `uploads.py` | Image type detection and filename handling |
| `rules.py` | Promo formula evaluator (`+ - * /`, `subtotal`, `quantity`) |
| `config/app.ini` | Default settings |
| `scripts/start.sh` | Starts the image's PostgreSQL, creates role and database `orders`, then runs the app |
| `Dockerfile`, `runtime-contract.json` | Deployment script for the harness MicroVM |

### Routes

| Method and path | What it does |
|---|---|
| `GET /health` | Status and PostgreSQL server version |
| `GET /version` | App, Python, Flask and minimum client versions |
| `GET /plugins` | Enabled plugins |
| `GET`, `POST /customers` | List, create (fills city and state from the postal service) |
| `GET`, `PUT`, `DELETE /customers/<id>` | Read, update name and tier, delete (409 if the customer has orders) |
| `GET`, `POST /products` | List, create |
| `GET`, `PUT`, `DELETE /products/<id>` | Read, update, delete (409 if used by an order) |
| `PUT`, `GET /products/<id>/image` | Upload and download one png, jpeg or gif (up to 1 MB), kept in a `bytea` column |
| `GET`, `POST /promos` | List and create promo codes (formula returns the discount in cents) |
| `POST /orders/quote` | Price an order without saving it |
| `GET`, `POST /orders` | List (optional `customer_id`), create (reduces stock) |
| `GET`, `DELETE /orders/<id>` | Read (optional `?tz=`), delete a cancelled order |
| `PUT /orders/<id>/status` | NEW to PAID to SHIPPED, or CANCELLED (gives stock back) |
| `GET /orders/<id>/converted` | Order total in another currency |
| `GET /reports/orders.csv` | CSV with optional `from`, `to` and `tz` |
| `GET /rates/<currency>` | Exchange rate, cached in the database, stale value if the service is down |
| `GET /lookup/postal/<country>/<postal_code>` | Postal lookup |

### Database tables

`customers`, `products`, `orders` (with `promo_code`), `order_items`, `exchange_rates`, `promo_codes`, `product_images`, plus indexes `idx_orders_customer` and `idx_order_items_order`.

## 4. Configuration

Order of precedence: environment variable,l then `.env`, then `config/app.ini`, then the built-in default.

| Setting | Variable | Default |
|---|---|---|
| Database | `DATABASE_URL` (URL or `host=... dbname=...` string) | `postgresql://orders:orders@localhost:5432/orders` |
| Port | `PORT` | 8000 |
| Tax rate | `TAX_RATE` | 0.08 |
| Exchange-rate cache | `RATE_CACHE_MINUTES` | 60 |
| Plugins | `ENABLED_PLUGINS` (comma separated) | none |
| Minimum client version | `min_client_version` in the INI file | 1.2.0 |
| INI file location | `APP_CONFIG` | `config/app.ini` |

## 5. Running it

```bash
docker compose up -d                   # PostgreSQL 14 on localhost:5432
python3.14 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python app.py
```

```bash
pip install -r requirements-dev.txt
pytest
```

## 6. Testing

- Each test gets a fresh, empty database. Two modes in the root `conftest.py`:
  - **Spawn (default):** `pytest-postgresql` starts a throwaway server from the PostgreSQL binaries (`pg_ctl`, `initdb`). Set `PG_CTL` if `pg_ctl` is not on the PATH.
  - **Existing server:** set `ORDERS_TEST_ADMIN_DSN`, or run as root with a server on `127.0.0.1:5432` as user `postgres`. This is the mode used in containers and the MicroVM, because PostgreSQL refuses to start as root.
- Both external services are mocked and the network is blocked, so the tests run offline.
- Project tests are in `tests/`. `tests/test_legacy_unittest.py` uses the old unittest aliases on purpose.
- Verified on Python 3.14: the 76 project tests pass against PostgreSQL 14 (Homebrew) and as root in `python:3.14-slim` with PostgreSQL 17.
- Verified on Python 3.8 before the upgrade: 363 tests pass (project tests and the 218 generated ones, counted after parametrization) against PostgreSQL 14. The 76 project tests also pass as root in `python:3.8-slim` with PostgreSQL 15.

### FA Test Harness baseline

| Item | Value |
|---|---|
| Job | `4efb6e75755f4bd4afe12c8c862b3e4e` (folder `upload_artifacts/<job>/`) |
| Runtime contract | `runtime-contract.json`: `python`, 3.8, start `sh scripts/start.sh`, health `/health`, port 8000 |
| Generated tests | 218: smoke 3, unit 74, API 33, database 23, external-service 15, error-handling 30, integration 25, regression 8, e2e 7 |
| Marked as needing an external resource | none. The e2e tests start the app as their own subprocess |
| Characterization tests | Pin three legacy quirks: `LooseVersion("")` raises `AttributeError`, `format_money(-5)` is `$-1.95`, and a postal answer without `state` raises `KeyError` |

At the time of writing the plan is not approved and no MicroVM baseline has run for this job.

## 7. Why it breaks on newer Python

See `docs/py38-legacy-notes.md` for the table. In short, each of these worked on 3.8 and 3.11 and has been replaced:

- 3.12 removes `distutils`, `imp`, `configparser.SafeConfigParser` and `readfp`, `locale.format` and the old `assertEquals` family.
- 3.13 removes `cgi`, `imghdr`, `pipes` and `unittest.makeSuite`, and `psycopg2-binary==2.9.9` has no wheel.
- 3.14 removes `ast.Num`, and Flask 2.2.5 fails because `pkgutil.get_loader` is gone.
- `pytest-postgresql==5.0.0` imports `pkg_resources`, which a fresh environment on 3.12 or later does not have.

`Logger.warn`, `logging.warn` and `datetime.utcnow()` still work through 3.14 but print deprecation warnings.

## 8. Known limitations

- `ensure_schema` runs on every connection. That is cheap for a fixture but is not how a production service should apply schema.
- The MicroVM image (Debian with PostgreSQL 17 started by `scripts/start.sh`) was built and tested with Docker locally but has not yet been run in the harness MicroVM.
- The PostgreSQL in the image trusts local connections without a password. It only exists inside the container or MicroVM.
