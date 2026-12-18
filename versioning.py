"""Client version checks. Clients send X-Client-Version; old ones are refused."""
import platform
from distutils.version import LooseVersion

import flask

APP_VERSION = "1.4.0"


def is_supported(client_version, minimum):
    """True when client_version >= minimum. Raises ValueError for text that is not a version."""
    try:
        return LooseVersion(client_version) >= LooseVersion(minimum)
    except TypeError:
        raise ValueError("not a version number: %r" % client_version)


def describe(minimum):
    return {
        "app": APP_VERSION,
        "min_client_version": minimum,
        "python": platform.python_version(),
        "flask": flask.__version__,
    }
