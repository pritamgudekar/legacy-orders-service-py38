import pytest

import rules
import settings
import versioning


def test_formula_adds_and_multiplies():
    assert rules.evaluate("subtotal * 0.05 + 100", subtotal=10000, quantity=1) == 600


def test_formula_can_use_quantity_and_unary_minus():
    assert rules.evaluate("-quantity * 10 + 50", subtotal=0, quantity=3) == 20


def test_formula_rejects_function_calls():
    with pytest.raises(ValueError):
        rules.evaluate("__import__('os').getcwd()", subtotal=1, quantity=1)


def test_formula_rejects_unknown_variables():
    with pytest.raises(ValueError):
        rules.evaluate("price * 2", subtotal=1, quantity=1)


def test_formula_rejects_invalid_syntax():
    with pytest.raises(ValueError):
        rules.evaluate("subtotal *", subtotal=1, quantity=1)


def test_loose_version_compares_numbers_not_text():
    assert versioning.is_supported("1.10.0", "1.2.0") is True
    assert versioning.is_supported("1.1.9", "1.2.0") is False


def test_non_numeric_client_version_is_rejected():
    with pytest.raises(ValueError):
        versioning.is_supported("abc", "1.2.0")


def test_settings_read_the_ini_file(tmp_path, monkeypatch):
    for name in ("DATABASE_URL", "TAX_RATE", "RATE_CACHE_MINUTES", "ENABLED_PLUGINS"):
        monkeypatch.delenv(name, raising=False)
    ini = tmp_path / "custom.ini"
    ini.write_text(
        "[service]\ndatabase_url = postgresql://u:p@db:5432/x\nmin_client_version = 2.0.0\n"
        "enabled_plugins = rounding, handling_fee\n[pricing]\ntax_rate = 0.2\n[rates]\ncache_minutes = 5\n"
    )
    values = settings.load(str(ini))
    assert values["database_url"] == "postgresql://u:p@db:5432/x"
    assert values["min_client_version"] == "2.0.0"
    assert values["enabled_plugins"] == ["rounding", "handling_fee"]
    assert values["tax_rate"] == 0.2
    assert values["rate_cache_minutes"] == 5


def test_environment_overrides_the_ini_file(tmp_path, monkeypatch):
    monkeypatch.setenv("TAX_RATE", "0.5")
    monkeypatch.setenv("DATABASE_URL", "postgresql://env@host/db")
    values = settings.load(str(tmp_path / "missing.ini"))
    assert values["tax_rate"] == 0.5
    assert values["database_url"] == "postgresql://env@host/db"


def test_missing_ini_file_falls_back_to_defaults(tmp_path, monkeypatch):
    for name in ("DATABASE_URL", "TAX_RATE", "RATE_CACHE_MINUTES", "ENABLED_PLUGINS"):
        monkeypatch.delenv(name, raising=False)
    values = settings.load(str(tmp_path / "missing.ini"))
    assert values == settings.DEFAULTS
