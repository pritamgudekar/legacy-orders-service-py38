import pytest

import app as app_module


@pytest.fixture
def client(orders_database):
    return app_module.app.test_client()


@pytest.fixture
def sql(orders_database):
    """Runs SQL straight on the test database and returns the rows as dicts."""
    import db

    def run(statement, params=()):
        conn = db.connect(orders_database)
        try:
            cur = db.execute(conn, statement, params)
            rows = [dict(r) for r in cur.fetchall()] if cur.description else []
            conn.commit()
            return rows
        finally:
            conn.close()
    return run


@pytest.fixture
def seeded(client):
    """Customer 1 (REGULAR) and product 1 (5000 cents, stock 10)."""
    assert client.post("/customers", json={"name": "Ada", "email": "ada@example.com"}).status_code == 201
    body = {"sku": "SKU-1", "name": "Widget", "price_cents": 5000, "stock": 10}
    assert client.post("/products", json=body).status_code == 201
    return client
