"""Redact display paths without changing the URI used for an authorized read."""
import os
import re
from ntpath import splitdrive
from urllib.parse import unquote, urlsplit, urlunsplit

_URI = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*://")
_BRACKETS = str.maketrans({"[": "［", "]": "］"})


_WINDOWS = os.name == "nt"
_ABSOLUTE_DRIVE = re.compile(r"^([A-Za-z]:)[/\\]+(.+)$")


def scan_path_identity(path):
    """Key Windows drive separator aliases without widening paths authorized for I/O."""
    if not _WINDOWS or not isinstance(path, str):
        return path
    match = _ABSOLUTE_DRIVE.fullmatch(path)
    if match:
        drive, tail = match.groups()
        # Keep the spelling/case of components, including on case-sensitive NTFS.
        # Device paths, UNC, Kodi URLs and non-drive paths are never rewritten.
        return drive.upper() + "\\" + tail.replace("/", "\\")
    if re.fullmatch(r"[A-Za-z]:[/\\]+", path):
        return path[:2].upper() + "\\"
    return path


def plain(value):
    return " ".join(str(value).split()).translate(_BRACKETS)


def report_path(value):
    """Keep local paths verbatim and strip Kodi URL credentials and options."""
    if not isinstance(value, str) or not value:
        return None
    uri = value.lstrip()
    if uri == value and _WINDOWS and _ABSOLUTE_DRIVE.fullmatch(value):
        return value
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


def _path_components(path):
    if "://" in path:
        # Split before decoding so an escaped slash is never a separator.
        _, _, tail = path.split("://", 1)[1].partition("/")
        return tuple(unquote(part) for part in tail.rstrip("/").split("/"))
    if splitdrive(path)[0]:
        path = path.rstrip("/\\").replace("\\", "/")
        if path.startswith("//"):
            # The UNC server is not a folder; the share and descendants are.
            return path[2:].partition("/")[2].split("/")
    return path.rstrip("/").split("/")


def _is_extras_name(name):
    return name.casefold() == "extras"


def is_extras_folder(path):
    """Recognize the exact Extras folder name using the path's separator rules."""
    return _is_extras_name(_path_components(path)[-1])


def is_in_extras(path):
    """Whether a file path has an ancestor folder called Extras."""
    return any(_is_extras_name(part) for part in _path_components(path)[:-1])
