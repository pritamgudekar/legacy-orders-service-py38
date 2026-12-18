"""Product image upload helpers."""
import cgi
import imghdr
import os

from six.moves.urllib.parse import quote

MIME_TYPES = {"png": "image/png", "jpeg": "image/jpeg", "gif": "image/gif"}


def detect_image_type(data):
    """Returns 'png', 'jpeg', 'gif' or None, from the bytes themselves."""
    kind = imghdr.what(None, h=data)
    return kind if kind in MIME_TYPES else None


def declared_content_type(header_value):
    value, _params = cgi.parse_header(header_value or "")
    return value.lower()


def upload_filename(disposition_header):
    """Reads filename="..." from a Content-Disposition header and makes it safe."""
    _value, params = cgi.parse_header(disposition_header or "")
    name = os.path.basename(params.get("filename") or "image")
    return quote(name) or "image"
