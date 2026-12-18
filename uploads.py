"""Product image upload helpers."""
import os

from six.moves.urllib.parse import quote

MIME_TYPES = {"png": "image/png", "jpeg": "image/jpeg", "gif": "image/gif"}


def detect_image_type(data):
    """Returns 'png', 'jpeg', 'gif' or None, from the bytes themselves."""
    # The same signature checks, in the same order, as the removed imghdr module.
    if data[6:10] in (b"JFIF", b"Exif"):
        return "jpeg"
    if data.startswith(b"\211PNG\r\n\032\n"):
        return "png"
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return "gif"
    return None


def _parse_params(s):
    while s[:1] == ";":
        s = s[1:]
        end = s.find(";")
        while end > 0 and (s.count('"', 0, end) - s.count('\\"', 0, end)) % 2:
            end = s.find(";", end + 1)
        if end < 0:
            end = len(s)
        yield s[:end].strip()
        s = s[end:]


def _parse_header(line):
    """Splits a Content-Type style header into its value and a dict of parameters,
    the way the removed cgi.parse_header did."""
    parts = _parse_params(";" + line)
    key = next(parts)
    pdict = {}
    for p in parts:
        i = p.find("=")
        if i >= 0:
            name = p[:i].strip().lower()
            value = p[i + 1:].strip()
            if len(value) >= 2 and value[0] == value[-1] == '"':
                value = value[1:-1]
                value = value.replace("\\\\", "\\").replace('\\"', '"')
            pdict[name] = value
    return key, pdict


def declared_content_type(header_value):
    value, _params = _parse_header(header_value or "")
    return value.lower()


def upload_filename(disposition_header):
    """Reads filename="..." from a Content-Disposition header and makes it safe."""
    _value, params = _parse_header(disposition_header or "")
    name = os.path.basename(params.get("filename") or "image")
    return quote(name) or "image"
