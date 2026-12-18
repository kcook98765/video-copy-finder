"""Kodi-side read-only adapters. No mutating Kodi calls are exposed here."""
from contextlib import contextmanager
import os
import re
import stat
from urllib.parse import unquote, urlsplit, urlunsplit

import xbmcvfs

from file_views import AVAILABLE, MISSING, NONFILE, UNVERIFIED, file_path, file_status
from folder_inspection import Entry, InspectionError, folder_path, network_name
from full_scan import VIDEO, DirectoryLimit, UnverifiedDirectory
from paths import scan_path_identity
import windows_inspection

NETWORK = {"smb", "nfs"}
SEPARATORS = re.compile(r"[/\\]")

ARCHIVES = frozenset({".zip", ".rar", ".7z", ".tar", ".gz", ".tgz", ".bz2", ".tbz2", ".xz", ".txz"})
ARCHIVE_SCHEMES = ("zip://", "rar://", "archive://", "7z://")
SIZE_ARCHIVE, SIZE_EXTENSION, SIZE_CONTAINER, SIZE_UNAVAILABLE = range(32351, 32355)


def compare_file_size(raw):
    """Stat one selected supported file through Kodi VFS without reading its contents."""
    status = file_status(raw, verify=True)
    path = file_path(raw)
    if path is None:
        reason = SIZE_CONTAINER if isinstance(raw, str) and raw.lower().startswith(ARCHIVE_SCHEMES) else status
        return status, None, reason, ""
    if status == NONFILE:
        return status, None, status, ""
    extension = os.path.splitext(path.parts[-1])[1].casefold()
    if extension not in VIDEO:
        reason = SIZE_ARCHIVE if extension in ARCHIVES or re.fullmatch(r"\.r\d{2}", extension) else SIZE_EXTENSION
        return status, None, reason, extension
    if status == MISSING:
        return status, None, MISSING, ""
    if not path.remote and status != AVAILABLE:
        return status, None, SIZE_UNAVAILABLE, ""
    try:
        info = xbmcvfs.Stat(path.path)
        mode = info.st_mode()
        kind = stat.S_IFMT(mode) if type(mode) is int and mode > 0 else 0
        if kind and kind != stat.S_IFREG:
            return NONFILE, None, NONFILE, ""
        size = info.st_size()
        if kind == stat.S_IFREG and type(size) is int and size >= 0:
            return AVAILABLE, size, 0, ""
    except (AttributeError, OSError, RuntimeError, TypeError, ValueError):
        pass
    return UNVERIFIED, None, SIZE_UNAVAILABLE, ""


def _scheme(path):
    return urlsplit(path).scheme.lower() if "://" in path else ""


def _check(path):
    try:
        # A Windows drive-root alias can look like a Kodi URI. Validate the
        # canonical absolute spelling here, but leave the caller's I/O path intact.
        key = scan_path_identity(path)
        if key != path and "://" in path:
            folder_path(key)
            s = ""
        else:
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


def _stamp(st):
    return (st.st_size, st.st_mtime_ns, st.st_ctime_ns, st.st_dev, st.st_ino, st.st_mode)


@contextmanager
def _local_directory(path):
    """Pin each component, opening it relative to the previous directory."""
    if (path.namespace != ("local",) or not hasattr(os, "O_NOFOLLOW") or not hasattr(os, "O_DIRECTORY")
            or os.scandir not in os.supports_fd or os.open not in os.supports_dir_fd
            or os.access not in os.supports_dir_fd):
        raise InspectionError("unsupported")
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    fd = os.open("/", flags)
    ancestry = []
    try:
        root = os.fstat(fd)
        ancestry.append((root.st_dev, root.st_ino))
        for part in path.raw_parts:
            child = os.open(part, flags, dir_fd=fd)
            os.close(fd)
            fd = child
            info = os.fstat(fd)
            ancestry.append((info.st_dev, info.st_ino))
        yield fd, tuple(ancestry)
    finally:
        os.close(fd)


def _network_stamp(path, kind):
    st = xbmcvfs.Stat(path)
    mode = st.st_mode()
    expected = stat.S_ISDIR if kind == "directory" else stat.S_ISREG
    size = st.st_size()
    if not expected(mode) or type(size) is not int or size < 0:
        raise InspectionError("unavailable")
    return (size, st.st_mtime(), st.st_ctime(), mode)


class KodiIO:
    def __init__(self, show_hidden=lambda: False):
        self.show_hidden = show_hidden

    def local_ancestry(self, path, check=lambda: None):
        if path.windows and os.name == "nt":
            return windows_inspection.ancestry(path, check)
        with _local_directory(path) as (_, ancestry):
            return ancestry

    def inspect(self, path, limit, check, *, expected=None, ancestor_limit=None):
        """Return a bounded metadata snapshot and a fixed stopping reason."""
        if path.windows and os.name == "nt":
            options = {} if ancestor_limit is None else {"ancestor_limit": ancestor_limit}
            return windows_inspection.inspect(path, limit, check, expected, **options)
        entries = []
        reason = ""
        if not path.remote:
            with _local_directory(path) as (fd, ancestry):
                before = (ancestry, _stamp(os.fstat(fd)))
                with os.scandir(fd) as listing:
                    for item in listing:
                        check()
                        if len(entries) == limit:
                            reason = "limit"
                            break
                        if not all(c.isprintable() for c in item.name):
                            reason = "unsafe"
                            break
                        try:
                            st = item.stat(follow_symlinks=False)
                            if stat.S_ISDIR(st.st_mode):
                                kind = "directory"
                            elif stat.S_ISREG(st.st_mode):
                                if not os.access(item.name, os.R_OK, dir_fd=fd, follow_symlinks=False):
                                    reason = "unavailable"
                                    break
                                kind = "file"
                            else:
                                entries.append(Entry(item.name, item.name, "unknown", (0,)))
                                reason = "unsafe"
                                break
                            entries.append(Entry(item.name, item.name, kind, _stamp(st)))
                        except OSError:
                            reason = "unavailable"
                            break
                if before[1] != _stamp(os.fstat(fd)):
                    reason = reason or "changed"
            return before, tuple(sorted(entries, key=lambda e: e.name)), reason

        base = path.path.rstrip("/") + "/"
        try:
            if not xbmcvfs.exists(base):
                raise InspectionError("unavailable")
            before = _network_stamp(base, "directory")
            dirs, files = xbmcvfs.listdir(base)
            check()
            if not (dirs or files):
                # Kodi's VFS can return two empty lists for a failed request.
                raise InspectionError("empty_network")
            if len(dirs) + len(files) > limit:
                # VFS listdir has no streaming interface. Do not copy the response.
                return before, (), "limit"
            seen = set()
            for kind, names in (("directory", dirs), ("file", files)):
                for raw in names:
                    check()
                    name = network_name(raw)
                    key = path.key(name)
                    if key in seen:
                        raise InspectionError("ambiguous")
                    seen.add(key)
                    valid = path.child(name, raw).path + ("/" if kind == "directory" else "")
                    if not xbmcvfs.exists(valid):
                        raise InspectionError("unavailable")
                    stamp = _network_stamp(valid, kind)
                    entries.append(Entry(name, raw, kind, stamp))
            if not xbmcvfs.exists(base):
                raise InspectionError("unavailable")
            if before != _network_stamp(base, "directory"):
                reason = "changed"
            elif not self.show_hidden():
                reason = "visibility"
        except InterruptedError:
            raise
        except (OSError, RuntimeError, ValueError) as error:
            if not entries:
                raise
            reason = error.args[0] if isinstance(error, InspectionError) else "unavailable"
        return before, tuple(sorted(entries, key=lambda e: e.name)), reason

    def verify_remote_file(self, path):
        """Positive single-item evidence on deliberate request; an error is not absence."""
        return _network_stamp(path.path, "file") if path.remote else ()

    def read_health_artwork(self, row, byte_limit):
        """Read only the same regular file observed in a stable POSIX scan."""
        path = row.path
        if (path.remote or path.windows or not row.ancestry or not path.parts
                or not 0 < row.size <= byte_limit or not hasattr(os, "O_NONBLOCK")):
            raise InspectionError("unsupported")
        with _local_directory(path.parent()) as (parent, ancestry):
            if ancestry != row.ancestry:
                raise InspectionError("changed")
            fd = os.open(path.raw_parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
            with os.fdopen(fd, "rb") as handle:
                before = os.fstat(handle.fileno())
                if not stat.S_ISREG(before.st_mode) or _stamp(before) != row.signature:
                    raise InspectionError("changed")
                data = handle.read(byte_limit + 1)
                if len(data) != row.size or _stamp(os.fstat(handle.fileno())) != row.signature:
                    raise InspectionError("changed")
                return data

    def listdir(self, path, *, limit=None, check=lambda: None):
        if not _check(path):
            directories, files = [], []
            with os.scandir(path) as entries:
                for index, entry in enumerate(entries):
                    check()
                    if limit is not None and index >= limit:
                        raise DirectoryLimit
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
        check()
        if not (dirs or files):
            # Kodi VFS can return two empty lists on a failed share request.
            # Conservatively report this rather than asserting an empty scan.
            raise UnverifiedDirectory
        if limit is not None and len(dirs) + len(files) > limit:
            raise DirectoryLimit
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
