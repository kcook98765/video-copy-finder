"""Redact display paths without changing the URI used for an authorized read."""
import re
from urllib.parse import urlsplit, urlunsplit


def display_path(value):
    if not isinstance(value, str):
        return ""
    if re.match(r"^[A-Za-z][A-Za-z0-9+.-]*://", value):
        try:
            parsed = urlsplit(value)
            if parsed.scheme.lower() not in {"smb", "nfs", "http", "https"}:
                return "[non-file Kodi path]"
            if "://" in parsed.path:
                return "[non-file Kodi path]"
            host = parsed.netloc.rsplit("@", 1)[-1]
            return urlunsplit((parsed.scheme, host, parsed.path, "", ""))
        except ValueError:
            return "[unavailable path]"
    return "".join(c for c in value if c.isprintable())
