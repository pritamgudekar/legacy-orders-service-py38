"""Legacy orders service: a small Flask + PostgreSQL backend (Python 3.14).

Customers, products and orders with full CRUD, promo codes, product images,
a CSV report, a tiny plugin system, plus two free external services
(exchange rates and postal code lookup).

Run:  python app.py        (listens on $PORT, default 8000)
Needs a PostgreSQL server: set DATABASE_URL (see .env.example).
"""
import csv
import io
import locale
import os
import re
import shlex
from datetime import datetime, timedelta, timezone

import psycopg2
import pytz
from dateutil import parser as date_parser
from flask import Flask, Response, g, jsonify, request

import db
import plugins
import pricing
import rules
import services
import settings
import uploads
import versioning

_settings = settings.load()

app = Flask(__name__)
app.config["DATABASE_URL"] = _settings["database_url"]
app.config["TAX_RATE"] = _settings["tax_rate"]
app.config["RATE_CACHE_MINUTES"] = _settings["rate_cache_minutes"]
app.config["MIN_CLIENT_VERSION"] = _settings["min_client_version"]
app.config["PLUGINS"] = plugins.discover(_settings["enabled_plugins"])
app.config["MAX_IMAGE_BYTES"] = 1024 * 1024

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
STAMP_FORMAT = "%Y-%m-%dT%H:%M:%SZ"


def now_iso():
    return datetime.now(timezone.utc).strftime(STAMP_FORMAT)


def get_db():
    if "db" not in g:
        g.db = db.connect(app.config["DATABASE_URL"])
    return g.db


@app.teardown_appcontext
def close_db(exc):
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


def error(message, status):
    return jsonify({"error": message}), status


def as_id(value):
    """Accepts 5 or "5" and returns an int the database can hold, else None."""
    if isinstance(value, str) and value.isdigit():
        value = int(value)
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    return value if 0 < value < 2 ** 31 else None


def to_local(stamp, zone_name):
    """Converts one of our UTC timestamps to the named time zone. Raises pytz.UnknownTimeZoneError."""
    zone = pytz.timezone(zone_name)
    moment = pytz.utc.localize(datetime.strptime(stamp, STAMP_FORMAT))
    return moment.astimezone(zone).strftime("%Y-%m-%dT%H:%M:%S%z")


@app.errorhandler(psycopg2.DataError)
def handle_data_error(exc):
    return error("a value in the request is out of range or has the wrong type", 400)


@app.errorhandler(psycopg2.OperationalError)
def handle_database_down(exc):
    app.logger.warning("database unavailable: %s", exc)
    return error("database unavailable", 503)


@app.before_request
def check_client_version():
    client_version = request.headers.get("X-Client-Version")
    if not client_version:
        return None
    minimum = app.config["MIN_CLIENT_VERSION"]
    try:
        supported = versioning.is_supported(client_version, minimum)
    except ValueError:
        return error("X-Client-Version is not a version number", 400)
    if not supported:
        return error("client version %s is no longer supported, minimum is %s" % (client_version, minimum), 426)
    return None


# ---------------------------------------------------------------- health

@app.route("/health", methods=["GET"])
def health():
    row = db.fetch_one(get_db(), "SELECT current_setting('server_version') AS version")
    return jsonify({"status": "UP", "database": "PostgreSQL " + row["version"]})


@app.route("/version", methods=["GET"])
def version():
    return jsonify(versioning.describe(app.config["MIN_CLIENT_VERSION"]))


@app.route("/plugins", methods=["GET"])
def list_plugins():
    return jsonify({"plugins": plugins.names(app.config["PLUGINS"])})


# ------------------------------------------------------------- customers

@app.route("/customers", methods=["GET"])
def list_customers():
    rows = db.fetch_all(get_db(), "SELECT * FROM customers ORDER BY id")
    return jsonify(rows)


@app.route("/customers", methods=["POST"])
def create_customer():
    body = request.get_json(silent=True) or {}
    name = (body.get("name") or "").strip()
    email = (body.get("email") or "").strip()
    tier = body.get("tier", "REGULAR")
    if not name:
        return error("name is required", 400)
    if not EMAIL_RE.match(email):
        return error("a valid email is required", 400)
    if tier not in pricing.DISCOUNT_RATES:
        return error("unknown tier: %s" % tier, 400)

    country = body.get("country")
    postal_code = body.get("postal_code")
    city = state = None
    warnings = []
    if country and postal_code:
        try:
            place = services.lookup_postal_code(country, postal_code)
        except services.ServiceError as e:
            app.logger.warning("postal lookup failed: %s", e)
            place = None
            warnings.append("postal lookup unavailable, city and state not filled in")
        else:
            if place is None:
                return error("unknown postal code", 400)
            city, state = place["city"], place["state_abbreviation"]

    conn = get_db()
    try:
        customer = db.fetch_one(
            conn,
            "INSERT INTO customers (name, email, tier, country, postal_code, city, state, created_at) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s) RETURNING *",
            (name, email, tier, country, postal_code, city, state, now_iso()),
        )
        conn.commit()
    except psycopg2.IntegrityError:
        conn.rollback()
        return error("a customer with this email already exists", 409)
    if warnings:
        customer["warnings"] = warnings
    return jsonify(customer), 201


@app.route("/customers/<int:customer_id>", methods=["GET"])
def get_customer(customer_id):
    customer = db.fetch_one(get_db(), "SELECT * FROM customers WHERE id = %s", (customer_id,))
    if customer is None:
        return error("customer not found", 404)
    return jsonify(customer)


@app.route("/customers/<int:customer_id>", methods=["PUT"])
def update_customer(customer_id):
    conn = get_db()
    existing = db.fetch_one(conn, "SELECT * FROM customers WHERE id = %s", (customer_id,))
    if existing is None:
        return error("customer not found", 404)
    body = request.get_json(silent=True) or {}
    name = (body.get("name") or existing["name"]).strip()
    tier = body.get("tier", existing["tier"])
    if tier not in pricing.DISCOUNT_RATES:
        return error("unknown tier: %s" % tier, 400)
    db.execute(conn, "UPDATE customers SET name = %s, tier = %s WHERE id = %s", (name, tier, customer_id))
    conn.commit()
    return jsonify(db.fetch_one(conn, "SELECT * FROM customers WHERE id = %s", (customer_id,)))


@app.route("/customers/<int:customer_id>", methods=["DELETE"])
def delete_customer(customer_id):
    conn = get_db()
    if db.fetch_one(conn, "SELECT id FROM customers WHERE id = %s", (customer_id,)) is None:
        return error("customer not found", 404)
    has_orders = db.fetch_one(conn, "SELECT id FROM orders WHERE customer_id = %s", (customer_id,))
    if has_orders:
        return error("customer has orders and cannot be deleted", 409)
    db.execute(conn, "DELETE FROM customers WHERE id = %s", (customer_id,))
    conn.commit()
    return "", 204


# -------------------------------------------------------------- products

@app.route("/products", methods=["GET"])
def list_products():
    return jsonify(db.fetch_all(get_db(), "SELECT * FROM products ORDER BY id"))


@app.route("/products", methods=["POST"])
def create_product():
    body = request.get_json(silent=True) or {}
    sku = (body.get("sku") or "").strip()
    name = (body.get("name") or "").strip()
    price = body.get("price_cents")
    stock = body.get("stock", 0)
    if not sku or not name:
        return error("sku and name are required", 400)
    if not isinstance(price, int) or price < 0:
        return error("price_cents must be a non-negative integer", 400)
    if not isinstance(stock, int) or stock < 0:
        return error("stock must be a non-negative integer", 400)
    conn = get_db()
    try:
        product = db.fetch_one(
            conn,
            "INSERT INTO products (sku, name, price_cents, stock, created_at) "
            "VALUES (%s, %s, %s, %s, %s) RETURNING *",
            (sku, name, price, stock, now_iso()),
        )
        conn.commit()
    except psycopg2.IntegrityError:
        conn.rollback()
        return error("a product with this sku already exists", 409)
    return jsonify(product), 201


@app.route("/products/<int:product_id>", methods=["GET"])
def get_product(product_id):
    product = db.fetch_one(get_db(), "SELECT * FROM products WHERE id = %s", (product_id,))
    if product is None:
        return error("product not found", 404)
    return jsonify(product)


@app.route("/products/<int:product_id>", methods=["PUT"])
def update_product(product_id):
    conn = get_db()
    existing = db.fetch_one(conn, "SELECT * FROM products WHERE id = %s", (product_id,))
    if existing is None:
        return error("product not found", 404)
    body = request.get_json(silent=True) or {}
    name = (body.get("name") or existing["name"]).strip()
    price = body.get("price_cents", existing["price_cents"])
    stock = body.get("stock", existing["stock"])
    if not isinstance(price, int) or price < 0 or not isinstance(stock, int) or stock < 0:
        return error("price_cents and stock must be non-negative integers", 400)
    db.execute(
        conn,
        "UPDATE products SET name = %s, price_cents = %s, stock = %s WHERE id = %s",
        (name, price, stock, product_id),
    )
    conn.commit()
    return jsonify(db.fetch_one(conn, "SELECT * FROM products WHERE id = %s", (product_id,)))


@app.route("/products/<int:product_id>", methods=["DELETE"])
def delete_product(product_id):
    conn = get_db()
    if db.fetch_one(conn, "SELECT id FROM products WHERE id = %s", (product_id,)) is None:
        return error("product not found", 404)
    used = db.fetch_one(conn, "SELECT id FROM order_items WHERE product_id = %s", (product_id,))
    if used:
        return error("product is used by an order and cannot be deleted", 409)
    db.execute(conn, "DELETE FROM products WHERE id = %s", (product_id,))
    conn.commit()
    return "", 204


@app.route("/products/<int:product_id>/image", methods=["PUT"])
def put_product_image(product_id):
    conn = get_db()
    if db.fetch_one(conn, "SELECT id FROM products WHERE id = %s", (product_id,)) is None:
        return error("product not found", 404)
    data = request.get_data()
    if not data:
        return error("image data is required", 400)
    if len(data) > app.config["MAX_IMAGE_BYTES"]:
        return error("image is larger than %d bytes" % app.config["MAX_IMAGE_BYTES"], 413)
    kind = uploads.detect_image_type(data)
    if kind is None:
        return error("unsupported image type, send a png, jpeg or gif", 415)
    mimetype = uploads.MIME_TYPES[kind]
    declared = uploads.declared_content_type(request.headers.get("Content-Type"))
    if declared not in ("", "application/octet-stream", mimetype):
        return error("content type %s does not match the image data (%s)" % (declared, mimetype), 415)
    filename = uploads.upload_filename(request.headers.get("Content-Disposition"))
    db.execute(
        conn,
        "INSERT INTO product_images (product_id, filename, content_type, size_bytes, data, created_at) "
        "VALUES (%s, %s, %s, %s, %s, %s) "
        "ON CONFLICT (product_id) DO UPDATE SET filename = EXCLUDED.filename, "
        "content_type = EXCLUDED.content_type, size_bytes = EXCLUDED.size_bytes, "
        "data = EXCLUDED.data, created_at = EXCLUDED.created_at",
        (product_id, filename, mimetype, len(data), psycopg2.Binary(data), now_iso()),
    )
    conn.commit()
    return jsonify({"product_id": product_id, "filename": filename, "content_type": mimetype, "size_bytes": len(data)})


@app.route("/products/<int:product_id>/image", methods=["GET"])
def get_product_image(product_id):
    row = db.fetch_one(get_db(), "SELECT * FROM product_images WHERE product_id = %s", (product_id,))
    if row is None:
        return error("image not found", 404)
    response = Response(bytes(row["data"]), mimetype=row["content_type"])
    response.headers["Content-Disposition"] = "inline; filename=%s" % row["filename"]
    return response


# ---------------------------------------------------------------- promos

@app.route("/promos", methods=["GET"])
def list_promos():
    return jsonify(db.fetch_all(get_db(), "SELECT * FROM promo_codes ORDER BY code"))


@app.route("/promos", methods=["POST"])
def create_promo():
    body = request.get_json(silent=True) or {}
    code = (body.get("code") or "").strip().upper()
    formula = (body.get("formula") or "").strip()
    if not code or not formula:
        return error("code and formula are required", 400)
    try:
        rules.evaluate(formula, subtotal=10000, quantity=1)
    except (ValueError, ZeroDivisionError) as e:
        return error("formula rejected: %s" % e, 400)
    conn = get_db()
    try:
        promo = db.fetch_one(
            conn,
            "INSERT INTO promo_codes (code, formula, created_at) VALUES (%s, %s, %s) RETURNING *",
            (code, formula, now_iso()),
        )
        conn.commit()
    except psycopg2.IntegrityError:
        conn.rollback()
        return error("a promo code with this name already exists", 409)
    return jsonify(promo), 201


# ---------------------------------------------------------------- orders

class OrderError(Exception):
    def __init__(self, message, status):
        Exception.__init__(self, message)
        self.message = message
        self.status = status


def load_order(conn, order_id):
    order = db.fetch_one(conn, "SELECT * FROM orders WHERE id = %s", (order_id,))
    if order is None:
        return None
    order["items"] = db.fetch_all(
        conn, "SELECT product_id, quantity, unit_price_cents FROM order_items WHERE order_id = %s ORDER BY id",
        (order_id,),
    )
    return order


def prepare_order(conn, body):
    """Validates an order request and prices it. Raises OrderError. Writes nothing."""
    customer = db.fetch_one(conn, "SELECT * FROM customers WHERE id = %s", (as_id(body.get("customer_id")),))
    if customer is None:
        raise OrderError("customer not found", 404)
    items = body.get("items")
    if not items or not isinstance(items, list):
        raise OrderError("items must be a non-empty list", 400)

    lines = []
    for item in items:
        if not isinstance(item, dict):
            raise OrderError("each item must be an object", 400)
        quantity = item.get("quantity")
        if not isinstance(quantity, int) or isinstance(quantity, bool) or quantity <= 0:
            raise OrderError("quantity must be a positive integer", 400)
        product = db.fetch_one(conn, "SELECT * FROM products WHERE id = %s", (as_id(item.get("product_id")),))
        if product is None:
            raise OrderError("product %s not found" % item.get("product_id"), 404)
        if product["stock"] < quantity:
            raise OrderError("not enough stock for %s" % product["sku"], 409)
        lines.append((product, quantity))

    subtotal = sum(p["price_cents"] * q for p, q in lines)
    promo_code = (body.get("promo_code") or "").strip().upper() or None
    promo_discount = 0
    if promo_code:
        promo = db.fetch_one(conn, "SELECT * FROM promo_codes WHERE code = %s", (promo_code,))
        if promo is None:
            raise OrderError("unknown promo code: %s" % promo_code, 400)
        try:
            value = rules.evaluate(promo["formula"], subtotal=subtotal, quantity=sum(q for _p, q in lines))
        except (ValueError, ZeroDivisionError) as e:
            raise OrderError("promo code %s could not be applied: %s" % (promo_code, e), 422)
        promo_discount = int(value + 0.5)

    totals = pricing.calculate_order_totals(
        [(p["price_cents"], q) for p, q in lines], customer["tier"], app.config["TAX_RATE"], promo_discount
    )
    totals = plugins.apply_totals(app.config["PLUGINS"], totals, customer)
    return {"customer": customer, "lines": lines, "totals": totals, "promo_code": promo_code}


@app.route("/orders/quote", methods=["POST"])
def quote_order():
    try:
        prepared = prepare_order(get_db(), request.get_json(silent=True) or {})
    except OrderError as e:
        return error(e.message, e.status)
    result = dict(prepared["totals"])
    result["promo_code"] = prepared["promo_code"]
    return jsonify(result)


@app.route("/orders", methods=["POST"])
def create_order():
    conn = get_db()
    try:
        prepared = prepare_order(conn, request.get_json(silent=True) or {})
    except OrderError as e:
        return error(e.message, e.status)
    customer, lines, totals = prepared["customer"], prepared["lines"], prepared["totals"]
    stamp = now_iso()
    try:
        row = db.fetch_one(
            conn,
            "INSERT INTO orders (customer_id, status, subtotal_cents, discount_cents, tax_cents, total_cents, "
            "promo_code, created_at, updated_at) VALUES (%s, 'NEW', %s, %s, %s, %s, %s, %s, %s) RETURNING id",
            (customer["id"], totals["subtotal_cents"], totals["discount_cents"], totals["tax_cents"],
             totals["total_cents"], prepared["promo_code"], stamp, stamp),
        )
        order_id = row["id"]
        for product, quantity in lines:
            db.execute(
                conn,
                "INSERT INTO order_items (order_id, product_id, quantity, unit_price_cents) VALUES (%s, %s, %s, %s)",
                (order_id, product["id"], quantity, product["price_cents"]),
            )
            db.execute(conn, "UPDATE products SET stock = stock - %s WHERE id = %s", (quantity, product["id"]))
        conn.commit()
    except psycopg2.IntegrityError:
        conn.rollback()
        return error("the order could not be saved, stock changed while it was placed", 409)
    return jsonify(load_order(conn, order_id)), 201


@app.route("/orders", methods=["GET"])
def list_orders():
    conn = get_db()
    customer_id = request.args.get("customer_id")
    if customer_id:
        if as_id(customer_id) is None:
            return error("customer_id must be a positive integer", 400)
        rows = db.fetch_all(conn, "SELECT * FROM orders WHERE customer_id = %s ORDER BY id", (customer_id,))
    else:
        rows = db.fetch_all(conn, "SELECT * FROM orders ORDER BY id")
    return jsonify(rows)


@app.route("/orders/<int:order_id>", methods=["GET"])
def get_order(order_id):
    order = load_order(get_db(), order_id)
    if order is None:
        return error("order not found", 404)
    zone_name = request.args.get("tz")
    if zone_name:
        try:
            order["created_at_local"] = to_local(order["created_at"], zone_name)
        except pytz.UnknownTimeZoneError:
            return error("unknown time zone: %s" % zone_name, 400)
    return jsonify(order)


@app.route("/orders/<int:order_id>/status", methods=["PUT"])
def update_order_status(order_id):
    conn = get_db()
    order = load_order(conn, order_id)
    if order is None:
        return error("order not found", 404)
    new_status = (request.get_json(silent=True) or {}).get("status")
    if new_status not in pricing.ORDER_STATUSES:
        return error("unknown status: %s" % new_status, 400)
    if not pricing.can_transition(order["status"], new_status):
        return error("cannot change status from %s to %s" % (order["status"], new_status), 409)
    if new_status == "CANCELLED":
        for item in order["items"]:
            db.execute(
                conn, "UPDATE products SET stock = stock + %s WHERE id = %s", (item["quantity"], item["product_id"])
            )
    db.execute(conn, "UPDATE orders SET status = %s, updated_at = %s WHERE id = %s", (new_status, now_iso(), order_id))
    conn.commit()
    return jsonify(load_order(conn, order_id))


@app.route("/orders/<int:order_id>", methods=["DELETE"])
def delete_order(order_id):
    conn = get_db()
    order = db.fetch_one(conn, "SELECT status FROM orders WHERE id = %s", (order_id,))
    if order is None:
        return error("order not found", 404)
    if order["status"] != "CANCELLED":
        return error("only cancelled orders can be deleted", 409)
    db.execute(conn, "DELETE FROM orders WHERE id = %s", (order_id,))
    conn.commit()
    return "", 204


# --------------------------------------------------------------- reports

@app.route("/reports/orders.csv", methods=["GET"])
def orders_report():
    conn = get_db()
    clauses, params = [], []
    for arg, operator_sql in (("from", ">="), ("to", "<")):
        value = request.args.get(arg)
        if not value:
            continue
        try:
            day = date_parser.parse(value).date()
        except (ValueError, OverflowError):
            return error("invalid %s date: %s" % (arg, value), 400)
        if arg == "to":
            day = day + timedelta(days=1)
        clauses.append("o.created_at %s %%s" % operator_sql)
        params.append(day.strftime("%Y-%m-%dT00:00:00Z"))
    where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
    rows = db.fetch_all(
        conn,
        "SELECT o.id, c.email, o.status, o.total_cents, o.created_at FROM orders o "
        "JOIN customers c ON c.id = o.customer_id" + where + " ORDER BY o.id",
        params,
    )
    zone_name = request.args.get("tz")
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(["order_id", "customer_email", "status", "total_usd", "created_at"])
    for row in rows:
        created = row["created_at"]
        if zone_name:
            try:
                created = to_local(created, zone_name)
            except pytz.UnknownTimeZoneError:
                return error("unknown time zone: %s" % zone_name, 400)
        total = locale.format_string("%.2f", row["total_cents"] / 100.0, grouping=True)
        writer.writerow([row["id"], row["email"], row["status"], total, created])
    filename = shlex.quote("orders-%s.csv" % datetime.now(timezone.utc).strftime("%Y%m%d"))
    response = Response(out.getvalue(), mimetype="text/csv")
    response.headers["Content-Disposition"] = "attachment; filename=%s" % filename
    return response


# ------------------------------------------------- external-service routes

def get_rate(conn, currency):
    """Returns (rate, stale). Uses the cache while it is fresh, falls back to
    a stale cached value if the service is down."""
    currency = currency.upper()
    cached = db.fetch_one(conn, "SELECT * FROM exchange_rates WHERE currency = %s", (currency,))
    if cached:
        fetched = datetime.strptime(cached["fetched_at"], STAMP_FORMAT)
        if datetime.now(timezone.utc).replace(tzinfo=None) - fetched < timedelta(minutes=app.config["RATE_CACHE_MINUTES"]):
            return cached["rate"], False
    try:
        rate = services.fetch_exchange_rate(currency)
    except services.ServiceError:
        if cached:
            return cached["rate"], True
        raise
    db.execute(
        conn,
        "INSERT INTO exchange_rates (currency, rate, fetched_at) VALUES (%s, %s, %s) "
        "ON CONFLICT (currency) DO UPDATE SET rate = EXCLUDED.rate, fetched_at = EXCLUDED.fetched_at",
        (currency, rate, now_iso()),
    )
    conn.commit()
    return rate, False


@app.route("/rates/<currency>", methods=["GET"])
def exchange_rate(currency):
    try:
        rate, stale = get_rate(get_db(), currency)
    except services.ServiceError as e:
        return error(str(e), 502)
    return jsonify({"base": "USD", "currency": currency.upper(), "rate": rate, "stale": stale})


@app.route("/orders/<int:order_id>/converted", methods=["GET"])
def converted_order_total(order_id):
    conn = get_db()
    order = db.fetch_one(conn, "SELECT * FROM orders WHERE id = %s", (order_id,))
    if order is None:
        return error("order not found", 404)
    currency = request.args.get("currency", "EUR")
    try:
        rate, stale = get_rate(conn, currency)
    except services.ServiceError as e:
        return error(str(e), 502)
    return jsonify({
        "order_id": order_id,
        "total_usd": pricing.format_money(order["total_cents"]),
        "currency": currency.upper(),
        "total_converted": pricing.convert_amount(order["total_cents"], rate),
        "stale": stale,
    })


@app.route("/lookup/postal/<country>/<postal_code>", methods=["GET"])
def postal_lookup(country, postal_code):
    try:
        place = services.lookup_postal_code(country, postal_code)
    except services.ServiceError as e:
        return error(str(e), 502)
    if place is None:
        return error("unknown postal code", 404)
    return jsonify(place)


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", "8000")))
