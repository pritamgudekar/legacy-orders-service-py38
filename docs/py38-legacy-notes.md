# What is deliberately "legacy" here

Checked by running the same code on each interpreter (macOS arm64, `uv` managed
Pythons). Delete this file before running a transformation if you do not want the
transformer to read it.

| Where | Legacy usage | Python 3.8 / 3.11 | Breaks on |
|---|---|---|---|
| `versioning.py` | `distutils.version.LooseVersion` | works | 3.12+ (module removed) |
| `plugins.py` | `imp.find_module` / `imp.load_module` | works | 3.12+ (module removed) |
| `settings.py` | `configparser.SafeConfigParser`, `readfp` | works | 3.12+ (removed) |
| `app.py` | `locale.format` (CSV report) | works | 3.12+ (removed) |
| `uploads.py` | `cgi.parse_header`, `imghdr.what` | works | 3.13+ (modules removed) |
| `app.py` | `pipes.quote` (CSV filename) | works | 3.13+ (module removed) |
| `rules.py` | `ast.Num` and `node.n` | works | 3.14 (removed) |
| `tests/test_legacy_unittest.py` | `assertEquals`, `assertRegexpMatches`, `assertRaisesRegexp`, `assertDictContainsSubset` | works | 3.12+ (removed) |
| same file | `unittest.makeSuite` | works | 3.13+ (removed) |
| `app.py`, `plugins.py`, `settings.py` | `Logger.warn`, `logging.warn`, `datetime.utcnow()` | works | still run, `DeprecationWarning` |
| `requirements.txt` | `psycopg2-binary==2.9.9` | wheel | 3.13+ (no wheel, source build fails) |
| `requirements.txt` | `Flask==2.2.5`, `Werkzeug==2.2.3` | works | 3.14 (`pkgutil.get_loader` removed) |
| `requirements-dev.txt` | `pytest-postgresql==5.0.0` (imports `pkg_resources`) | works | any Python where setuptools 81 or newer is installed, which is the default from 3.12 |

## After the upgrade to Python 3.14

| Where | Replacement |
|---|---|
| `versioning.py` | A private port of the `LooseVersion` comparison rules (same results, no new dependency); Flask version from `importlib.metadata` |
| `plugins.py` | `importlib.machinery.PathFinder.find_spec` and `importlib.util.spec_from_file_location` |
| `settings.py` | `configparser.ConfigParser`, `read_file` |
| `app.py` | `locale.format_string`, `shlex.quote`, `datetime.now(timezone.utc)` |
| `uploads.py` | Private ports of the `cgi.parse_header` parsing and the `imghdr` png/jpeg/gif checks (same results) |
| `rules.py` | `ast.Constant` with a numeric value check, `node.value` |
| `tests/test_legacy_unittest.py` | `assertEqual`, `assertRegex`, `assertRaisesRegex`, `assertLessEqual` on `dict.items()`, `TestLoader().loadTestsFromTestCase` |
| `app.py`, `plugins.py`, `settings.py` | `Logger.warning`, `logging.warning` |
| `requirements*.txt` | Releases that support 3.14; see `docs/CHANGES-AND-STACK.md` |
