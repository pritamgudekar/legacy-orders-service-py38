import pytest

import app as app_module
import plugins

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 24
GIF = b"GIF89a" + b"\x00" * 24
JPEG = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00" + b"\x00" * 24


def place_order(client, quantity=1, promo_code=None, customer_id=1, product_id=1):
    body = {"customer_id": customer_id, "items": [{"product_id": product_id, "quantity": quantity}]}
    if promo_code:
        body["promo_code"] = promo_code
    return client.post("/orders", json=body)


# ------------------------------------------------------- health and version

def test_health_reports_the_postgresql_server_version(client):
    body = client.get("/health").get_json()
    assert body["status"] == "UP"
    assert body["database"].startswith("PostgreSQL ")


def test_version_endpoint_reports_app_python_and_flask(client):
    body = client.get("/version").get_json()
    assert body["app"] == "1.4.0"
    assert body["min_client_version"] == "1.2.0"
    assert body["python"].count(".") == 2
    assert body["flask"]


def test_old_client_version_is_refused_with_426(client):
    resp = client.get("/customers", headers={"X-Client-Version": "1.1.9"})
    assert resp.status_code == 426


def test_newer_client_version_is_accepted_even_with_a_longer_number(client):
    resp = client.get("/customers", headers={"X-Client-Version": "1.10.0"})
    assert resp.status_code == 200


def test_client_version_that_is_not_a_number_is_a_bad_request(client):
    resp = client.get("/customers", headers={"X-Client-Version": "abc"})
    assert resp.status_code == 400


def test_database_down_returns_503(client, monkeypatch):
    monkeypatch.setitem(app_module.app.config, "DATABASE_URL", "host=127.0.0.1 port=1 user=x dbname=x connect_timeout=2")
    resp = client.get("/health")
    assert resp.status_code == 503
    assert resp.get_json() == {"error": "database unavailable"}


# ------------------------------------------------------------------ plugins

def test_plugins_endpoint_lists_enabled_plugins(client, monkeypatch):
    monkeypatch.setitem(app_module.app.config, "PLUGINS", plugins.discover(["rounding"]))
    assert client.get("/plugins").get_json() == {"plugins": ["rounding"]}


def test_missing_plugin_is_skipped():
    assert plugins.discover(["does_not_exist"]) == []


def test_plugins_change_the_order_total_in_the_order_they_are_enabled(seeded, monkeypatch):
    seeded.put("/products/1", json={"price_cents": 1234})
    monkeypatch.setitem(app_module.app.config, "PLUGINS", plugins.discover(["handling_fee", "rounding"]))
    quote = seeded.post("/orders/quote", json={"customer_id": 1, "items": [{"product_id": 1, "quantity": 1}]})
    assert quote.get_json()["total_cents"] == 1585
    assert place_order(seeded).get_json()["total_cents"] == 1585


# -------------------------------------------------------------------- promos

def test_promo_code_is_created_with_an_upper_case_name(client):
    resp = client.post("/promos", json={"code": "welcome5", "formula": "subtotal * 0.05 + 100"})
    assert resp.status_code == 201
    assert resp.get_json()["code"] == "WELCOME5"
    assert [p["code"] for p in client.get("/promos").get_json()] == ["WELCOME5"]


@pytest.mark.parametrize("formula", ["__import__('os')", "subtotal / 0", "price * 2", "subtotal *"])
def test_unsafe_or_broken_promo_formulas_are_rejected(client, formula):
    resp = client.post("/promos", json={"code": "BAD", "formula": formula})
    assert resp.status_code == 400


def test_duplicate_promo_code_is_a_conflict(client):
    client.post("/promos", json={"code": "ONE", "formula": "100"})
    assert client.post("/promos", json={"code": "one", "formula": "200"}).status_code == 409


def test_quote_applies_the_promo_before_tax(seeded):
    seeded.post("/promos", json={"code": "WELCOME5", "formula": "subtotal * 0.05 + 100"})
    body = {"customer_id": 1, "items": [{"product_id": 1, "quantity": 2}], "promo_code": "welcome5"}
    quote = seeded.post("/orders/quote", json=body).get_json()
    assert quote["subtotal_cents"] == 10000
    assert quote["promo_discount_cents"] == 600
    assert quote["discount_cents"] == 600
    assert quote["tax_cents"] == 752
    assert quote["total_cents"] == 10152
    assert seeded.get("/products/1").get_json()["stock"] == 10


def test_order_keeps_the_promo_code_and_reduces_stock(seeded):
    seeded.post("/promos", json={"code": "FLAT", "formula": "500"})
    order = place_order(seeded, promo_code="flat").get_json()
    assert order["promo_code"] == "FLAT"
    assert order["discount_cents"] == 500
    assert seeded.get("/products/1").get_json()["stock"] == 9


def test_promo_discount_cannot_be_more_than_the_subtotal(seeded):
    seeded.post("/promos", json={"code": "HUGE", "formula": "subtotal * 2"})
    order = place_order(seeded, promo_code="HUGE").get_json()
    assert order["discount_cents"] == 5000
    assert order["total_cents"] == 0


def test_unknown_promo_code_is_a_bad_request(seeded):
    resp = place_order(seeded, promo_code="NOPE")
    assert resp.status_code == 400
    assert resp.get_json() == {"error": "unknown promo code: NOPE"}


# ------------------------------------------------------------ product images

def put_image(client, data, content_type="image/png", disposition='attachment; filename="logo.png"', product_id=1):
    return client.put(
        "/products/%d/image" % product_id, data=data,
        headers={"Content-Type": content_type, "Content-Disposition": disposition},
    )


@pytest.mark.parametrize("data,content_type", [(PNG, "image/png"), (GIF, "image/gif"), (JPEG, "image/jpeg")])
def test_image_is_stored_and_returned_byte_for_byte(seeded, data, content_type):
    resp = put_image(seeded, data, content_type)
    assert resp.status_code == 200
    assert resp.get_json()["content_type"] == content_type
    fetched = seeded.get("/products/1/image")
    assert fetched.status_code == 200
    assert fetched.data == data
    assert fetched.mimetype == content_type


def test_image_filename_is_cleaned_of_folders_and_spaces(seeded):
    resp = put_image(seeded, PNG, disposition='attachment; filename="../../my logo.png"')
    assert resp.get_json()["filename"] == "my%20logo.png"


def test_uploading_a_second_image_replaces_the_first(seeded, sql):
    put_image(seeded, PNG)
    put_image(seeded, GIF, "image/gif")
    assert sql("SELECT count(*) AS n FROM product_images") == [{"n": 1}]
    assert seeded.get("/products/1/image").data == GIF


def test_text_is_not_accepted_as_an_image(seeded):
    assert put_image(seeded, b"just some text", "image/png").status_code == 415


def test_declared_type_must_match_the_image_bytes(seeded):
    resp = put_image(seeded, PNG, "image/jpeg")
    assert resp.status_code == 415


def test_image_that_is_too_large_is_refused(seeded, monkeypatch):
    monkeypatch.setitem(app_module.app.config, "MAX_IMAGE_BYTES", 16)
    assert put_image(seeded, PNG).status_code == 413


def test_image_for_a_missing_product_is_404(client):
    assert put_image(client, PNG, product_id=99).status_code == 404


def test_missing_image_is_404(seeded):
    assert seeded.get("/products/1/image").status_code == 404


def test_deleting_a_product_deletes_its_image(seeded, sql):
    put_image(seeded, PNG)
    assert seeded.delete("/products/1").status_code == 204
    assert sql("SELECT count(*) AS n FROM product_images") == [{"n": 0}]


# ------------------------------------------------------------------- reports

def test_report_has_a_header_and_one_row_per_order(seeded):
    place_order(seeded)
    resp = seeded.get("/reports/orders.csv")
    lines = resp.data.decode("utf-8").splitlines()
    assert resp.mimetype == "text/csv"
    assert lines[0] == "order_id,customer_email,status,total_usd,created_at"
    assert len(lines) == 2
    assert lines[1].startswith("1,ada@example.com,NEW,54.00,")


def test_report_filename_comes_from_the_date(seeded):
    disposition = seeded.get("/reports/orders.csv").headers["Content-Disposition"]
    assert disposition.startswith("attachment; filename=orders-")
    assert disposition.endswith(".csv")


def test_report_can_be_filtered_by_date(seeded):
    place_order(seeded)
    assert len(seeded.get("/reports/orders.csv?from=2999-01-01").data.decode().splitlines()) == 1
    assert len(seeded.get("/reports/orders.csv?to=2000-01-01").data.decode().splitlines()) == 1
    assert len(seeded.get("/reports/orders.csv?from=2000-01-01&to=2999-12-31").data.decode().splitlines()) == 2


def test_report_rejects_a_date_it_cannot_read(seeded):
    assert seeded.get("/reports/orders.csv?from=not-a-date").status_code == 400


def test_report_times_can_be_shown_in_another_time_zone(seeded):
    place_order(seeded)
    line = seeded.get("/reports/orders.csv?tz=Asia/Kolkata").data.decode().splitlines()[1]
    assert line.endswith("+0530")


def test_order_can_be_read_in_another_time_zone(seeded):
    place_order(seeded)
    assert seeded.get("/orders/1?tz=Asia/Kolkata").get_json()["created_at_local"].endswith("+0530")
    assert seeded.get("/orders/1?tz=Mars/Base").status_code == 400


# ------------------------------------------------------ database behaviour

def test_negative_stock_is_blocked_by_the_database(seeded):
    import db
    import psycopg2
    conn = db.connect(app_module.app.config["DATABASE_URL"])
    try:
        with pytest.raises(psycopg2.IntegrityError):
            db.execute(conn, "UPDATE products SET stock = -1 WHERE id = 1")
    finally:
        conn.close()


def test_deleting_an_order_removes_its_items(seeded, sql):
    place_order(seeded)
    seeded.put("/orders/1/status", json={"status": "CANCELLED"})
    assert seeded.delete("/orders/1").status_code == 204
    assert sql("SELECT count(*) AS n FROM order_items") == [{"n": 0}]


def test_order_that_loses_a_stock_race_is_rolled_back(seeded, sql, monkeypatch):
    real_prepare = app_module.prepare_order

    def prepare_then_sell_out(conn, body):
        prepared = real_prepare(conn, body)
        sql("UPDATE products SET stock = 0 WHERE id = 1")
        return prepared

    monkeypatch.setattr(app_module, "prepare_order", prepare_then_sell_out)
    resp = place_order(seeded, quantity=3)
    assert resp.status_code == 409
    assert sql("SELECT count(*) AS n FROM orders") == [{"n": 0}]
    assert sql("SELECT count(*) AS n FROM order_items") == [{"n": 0}]


def test_price_that_does_not_fit_the_column_is_a_bad_request(client):
    resp = client.post("/products", json={"sku": "BIG", "name": "Big", "price_cents": 3000000000})
    assert resp.status_code == 400


def test_order_list_filter_must_be_a_number(client):
    assert client.get("/orders?customer_id=abc").status_code == 400


def test_order_with_a_text_customer_id_says_customer_not_found(client):
    resp = client.post("/orders", json={"customer_id": "abc", "items": [{"product_id": 1, "quantity": 1}]})
    assert resp.status_code == 404
