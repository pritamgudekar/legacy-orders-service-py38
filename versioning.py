"""Client version checks. Clients send X-Client-Version; old ones are refused."""
import platform
import re
from importlib import metadata

APP_VERSION = "1.4.0"


class _LooseVersion:
    """The comparison rules of the removed distutils.version.LooseVersion.

    The text is split into runs of digits (compared as numbers) and runs of
    letters (compared as text); dots only separate components.
    """

    component_re = re.compile(r"(\d+ | [a-z]+ | \.)", re.VERBOSE)

    def __init__(self, vstring=None):
        if vstring:
            self.parse(vstring)

    def parse(self, vstring):
        self.vstring = vstring
        components = [x for x in self.component_re.split(vstring) if x and x != "."]
        for i, obj in enumerate(components):
            try:
                components[i] = int(obj)
            except ValueError:
                pass
        self.version = components

    def _cmp(self, other):
        if isinstance(other, str):
            other = _LooseVersion(other)
        elif not isinstance(other, _LooseVersion):
            return NotImplemented
        if self.version == other.version:
            return 0
        if self.version < other.version:
            return -1
        return 1

    def __ge__(self, other):
        c = self._cmp(other)
        if c is NotImplemented:
            return c
        return c >= 0


def is_supported(client_version, minimum):
    """True when client_version >= minimum. Raises ValueError for text that is not a version."""
    try:
        return _LooseVersion(client_version) >= _LooseVersion(minimum)
    except TypeError:
        raise ValueError("not a version number: %r" % client_version)


def describe(minimum):
    return {
        "app": APP_VERSION,
        "min_client_version": minimum,
        "python": platform.python_version(),
        "flask": metadata.version("flask"),
    }
