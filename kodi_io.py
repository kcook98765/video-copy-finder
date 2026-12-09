"""Kodi-side read-only adapters. No mutating Kodi calls are exposed here."""
from contextlib import contextmanager
import os
import re
from urllib.parse import unquote, urlsplit, urlunsplit

import xbmcvfs

NETWORK = {"smb", "nfs"}
SEPARATORS = re.compile(r"[/\\]")


def _scheme(path):
    return urlsplit(path).scheme.lower() if "://" in path else ""


def _check(path):
    try:
        s = _scheme(path)
        parsed = urlsplit(path) if s else None
        if s not in NETWORK and s:
            raise OSError("unsupported source")
        if parsed and (not parsed.netloc or parsed.query or parsed.fragment):
            raise OSError("unsupported network path")
        if not s and (not os.path.isabs(path) or os.path.islink(path)):
            raise OSError("unsupported local path")
    except ValueError:
        raise OSError("invalid source") from None
    return s


def _safe_name(name):
    decoded = unquote(name)
    return (bool(name) and decoded not in (".", "..")
            and not SEPARATORS.search(decoded) and not any(c in decoded for c in ("\x00", "?", "#")))


class KodiIO:
    def listdir(self, path):
        if not _check(path):
            directories, files = [], []
            with os.scandir(path) as entries:
                for entry in entries:
                    if entry.is_dir(follow_symlinks=False):
                        directories.append(entry.path)
                    elif entry.is_file(follow_symlinks=False):
                        files.append(entry.path)
            return directories, files

        base = path.rstrip("/") + "/"
        if not xbmcvfs.exists(base):
            raise OSError("unavailable network folder")
        try:
            dirs, files = xbmcvfs.listdir(base)
        except RuntimeError:
            raise OSError("unavailable network folder") from None
        if not (dirs or files):
            # Kodi VFS can return two empty lists on a failed share request.
            # Conservatively report this rather than asserting an empty scan.
            raise OSError("empty or unavailable network folder")
        parts = urlsplit(base)
        def children(names):
            result = []
            for name in names:
                if not _safe_name(name):
                    raise OSError("unsafe directory entry")
                child = urlunsplit((parts.scheme, parts.netloc, parts.path + name, "", ""))
                result.append(child)
            return result
        return children(dirs), children(files)

    def signature(self, path):
        if not _check(path):
            st = os.stat(path, follow_symlinks=False)
            return (st.st_size, st.st_mtime_ns, st.st_ctime_ns, st.st_dev, st.st_ino)
        try:
            st = xbmcvfs.Stat(path)
            return (st.st_size(), st.st_mtime(), st.st_ctime())
        except RuntimeError:
            raise OSError("network stat failed") from None

    @contextmanager
    def open(self, path):
        if not _check(path):
            flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
            with os.fdopen(os.open(path, flags), "rb") as f:
                yield f
            return

        class Binary:
            def read(self, size):
                try:
                    return bytes(file.readBytes(size))
                except RuntimeError:
                    raise OSError("network read failed") from None
        try:
            file = xbmcvfs.File(path)
        except RuntimeError:
            raise OSError("network open failed") from None
        try:
            yield Binary()
        finally:
            file.close()
