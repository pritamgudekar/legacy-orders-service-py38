"""Test setup. The tests run against a real PostgreSQL server, one empty database per test.

Two ways to get the server:
  * Default: pytest-postgresql starts a throwaway server from the PostgreSQL
    binaries (pg_ctl, initdb) on this machine. Set PG_CTL to point at a specific pg_ctl.
  * An already running server: set ORDERS_TEST_ADMIN_DSN to a connection string of a
    role that may CREATE DATABASE. When the tests run as root (a container or
    MicroVM, where PostgreSQL refuses to start itself) and a server answers on
    127.0.0.1:5432 as user postgres, that server is used automatically.
"""
import glob
import os
import shutil
import uuid

import psycopg2
import pytest
from pytest_postgresql import factories

LOCAL_ADMIN_DSN = "host=127.0.0.1 port=5432 user=postgres dbname=postgres connect_timeout=3"


def _find_pg_ctl():
    found = os.environ.get("PG_CTL") or shutil.which("pg_ctl")
    if found:
        return found
    patterns = [
        "/usr/lib/postgresql/*/bin/pg_ctl",
        "/usr/pgsql-*/bin/pg_ctl",
        "/opt/homebrew/opt/postgresql*/bin/pg_ctl",
        "/usr/local/opt/postgresql*/bin/pg_ctl",
    ]
    candidates = sorted(p for pattern in patterns for p in glob.glob(pattern))
    return candidates[-1] if candidates else "pg_ctl"


postgresql_proc = factories.postgresql_proc(executable=_find_pg_ctl())
postgresql = factories.postgresql("postgresql_proc")


@pytest.fixture(scope="session")
def external_postgres():
    """Connection string of a server that is already running, or None to start one."""
    explicit = os.environ.get("ORDERS_TEST_ADMIN_DSN")
    if explicit:
        return explicit
    if hasattr(os, "geteuid") and os.geteuid() == 0:
        try:
            psycopg2.connect(LOCAL_ADMIN_DSN).close()
        except psycopg2.OperationalError:
            return None
        return LOCAL_ADMIN_DSN
    return None


def _with_dbname(dsn, dbname):
    parts = [p for p in dsn.split() if not p.startswith("dbname=")]
    return " ".join(parts + ["dbname=%s" % dbname])


@pytest.fixture
def orders_database(request, external_postgres, monkeypatch):
    """Points the app at a fresh, empty database. Returns its connection string."""
    import app as app_module

    created = None
    if external_postgres:
        created = "orders_test_" + uuid.uuid4().hex[:12]
        admin = psycopg2.connect(external_postgres)
        admin.autocommit = True
        admin.cursor().execute('CREATE DATABASE "%s" TEMPLATE template0' % created)
        admin.close()
        dsn = _with_dbname(external_postgres, created)
    else:
        info = request.getfixturevalue("postgresql").info
        dsn = "host=%s port=%s user=%s dbname=%s" % (info.host, info.port, info.user, info.dbname)

    monkeypatch.setitem(app_module.app.config, "DATABASE_URL", dsn)
    monkeypatch.setitem(app_module.app.config, "TAX_RATE", 0.08)
    monkeypatch.setitem(app_module.app.config, "RATE_CACHE_MINUTES", 60)
    monkeypatch.setitem(app_module.app.config, "PLUGINS", [])
    monkeypatch.setitem(app_module.app.config, "TESTING", True)
    try:
        yield dsn
    finally:
        if created:
            admin = psycopg2.connect(external_postgres)
            admin.autocommit = True
            admin.cursor().execute('DROP DATABASE IF EXISTS "%s" WITH (FORCE)' % created)
            admin.close()
