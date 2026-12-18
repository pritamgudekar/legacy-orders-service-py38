"""Settings: an INI file with environment variable overrides."""
import configparser
import logging
import os

from dotenv import load_dotenv

DEFAULT_INI = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config", "app.ini")

DEFAULTS = {
    "database_url": "postgresql://orders:orders@localhost:5432/orders",
    "min_client_version": "1.2.0",
    "enabled_plugins": [],
    "tax_rate": 0.08,
    "rate_cache_minutes": 60,
}


def load(path=None):
    load_dotenv()
    path = path or os.environ.get("APP_CONFIG", DEFAULT_INI)
    values = dict(DEFAULTS)
    parser = configparser.ConfigParser()
    if os.path.exists(path):
        with open(path) as f:
            parser.read_file(f)
        if parser.has_option("service", "database_url"):
            values["database_url"] = parser.get("service", "database_url")
        if parser.has_option("service", "min_client_version"):
            values["min_client_version"] = parser.get("service", "min_client_version")
        if parser.has_option("service", "enabled_plugins"):
            raw = parser.get("service", "enabled_plugins")
            values["enabled_plugins"] = [p.strip() for p in raw.split(",") if p.strip()]
        if parser.has_option("pricing", "tax_rate"):
            values["tax_rate"] = parser.getfloat("pricing", "tax_rate")
        if parser.has_option("rates", "cache_minutes"):
            values["rate_cache_minutes"] = parser.getint("rates", "cache_minutes")
    else:
        logging.warning("config file %s not found, using built-in defaults", path)

    if os.environ.get("DATABASE_URL"):
        values["database_url"] = os.environ["DATABASE_URL"]
    if os.environ.get("TAX_RATE"):
        values["tax_rate"] = float(os.environ["TAX_RATE"])
    if os.environ.get("RATE_CACHE_MINUTES"):
        values["rate_cache_minutes"] = int(os.environ["RATE_CACHE_MINUTES"])
    if os.environ.get("ENABLED_PLUGINS"):
        values["enabled_plugins"] = [p.strip() for p in os.environ["ENABLED_PLUGINS"].split(",") if p.strip()]
    return values
