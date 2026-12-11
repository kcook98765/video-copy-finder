"""Redact display paths without changing the URI used for an authorized read."""
import re
from urllib.parse import unquote, urlsplit, urlunsplit

_URI = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*://")
_BRACKETS = str.maketrans({"[": "［", "]": "］"})


def plain(value):
    return " ".join(str(value).split()).translate(_BRACKETS)


def report_path(value):
    """Keep local paths verbatim and strip Kodi URL credentials and options."""
    if not isinstance(value, str) or not value:
        return None
    uri = value.lstrip()
    if not _URI.match(uri):
        return value
    try:
        parsed = urlsplit(uri.split("|", 1)[0])
        if parsed.scheme not in {"smb", "nfs", "http", "https"}:
            return "[non-file Kodi path]"
        host = parsed.netloc.rsplit("@", 1)[-1]
        decoded = unquote(host)
        if (not parsed.hostname or set(decoded) & set("@/?#|\\")
                or any(not c.isprintable() or c.isspace() for c in decoded)
                or "://" in unquote(parsed.path)):
            return "[unavailable path]"
        _ = parsed.port
        return urlunsplit((parsed.scheme, host, parsed.path, "", ""))
    except ValueError:
        return "[unavailable path]"


def display_path(value):
    return "".join(c for c in (report_path(value) or "") if c.isprintable())
