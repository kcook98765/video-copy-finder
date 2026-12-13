"""Display-only file data derived from the current scan."""
from dataclasses import dataclass, field as dataclass_field
import ntpath
import os
import stat
from urllib.parse import unquote, urlsplit

from folder_inspection import InspectionError, folder_path
from paths import display_path, is_in_extras, plain


def shorten(text, limit):
    if len(text) <= limit:
        return text
    left = (limit - 1) // 2
    return text[:left] + "…" + text[-(limit - left - 1):]


ABSENT, NONFILE, UNVERIFIED, MISSING, AVAILABLE = range(32300, 32305)


def file_path(raw):
    if not isinstance(raw, str) or raw.endswith(("/", "\\")):
        return None
    try:
        parsed = folder_path(raw)
    except InspectionError:
        return None
    return parsed if parsed.parts and (not parsed.remote or len(parsed.parts) > 1) else None


def file_status(raw, *, verify=False, max_size=None):
    """Only inspect the selected local file; a VFS error is not evidence of absence."""
    if raw is None or raw == "":
        return ABSENT
    parsed = file_path(raw)
    if parsed is None:
        return NONFILE
    # Explicitly remote or excessively deep paths are not probed during Compare.
    if not verify or parsed.remote or len(parsed.parts) > 40:
        return UNVERIFIED
    if parsed.windows:
        if max_size is not None:
            return UNVERIFIED
        if os.name != "nt" or parsed.base.startswith("\\" * 2):
            return UNVERIFIED
        # The Windows adapter checks reparse, offline and non-disk attributes.
        from windows_inspection import selected_file_status
        try:
            mode = selected_file_status(parsed)
        except OSError:
            return UNVERIFIED
        return MISSING if mode is None else AVAILABLE if mode == stat.S_IFREG else NONFILE
    if (not hasattr(os, "O_DIRECTORY") or not hasattr(os, "O_NOFOLLOW")
            or os.open not in os.supports_dir_fd or os.stat not in os.supports_dir_fd
            or os.stat not in os.supports_follow_symlinks):
        return UNVERIFIED
    fd = None
    try:
        flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
        fd = os.open("/", flags)
        for component in parsed.raw_parts[:-1]:
            child = os.open(component, flags, dir_fd=fd)
            os.close(fd)
            fd = child
        try:
            info = os.stat(parsed.raw_parts[-1], dir_fd=fd, follow_symlinks=False)
        except FileNotFoundError:
            return MISSING
        if not stat.S_ISREG(info.st_mode):
            return NONFILE
        if max_size is not None and not 0 < info.st_size <= max_size:
            return UNVERIFIED
        return AVAILABLE
    except OSError:
        return UNVERIFIED
    finally:
        if fd is not None:
            os.close(fd)


def sidecar_poster(raw):
    """Check at most three exact file-specific local sidecar names, not a folder or title search."""
    parsed = file_path(raw)
    if parsed is None or parsed.remote or parsed.windows:
        return ""
    stem, extension = os.path.splitext(parsed.path)
    if not stem or not extension:
        return ""
    candidates = []
    for ext in (".jpg", ".jpeg", ".png"):
        candidate = stem + "-poster" + ext
        if file_status(candidate, verify=True, max_size=16 * 1024 * 1024) == AVAILABLE:
            candidates.append(candidate)
    return candidates[0] if len(candidates) == 1 else ""


def indexed_poster(art):
    """Use only the exact Kodi-assigned poster; do not search by title or derive a URL."""
    ref = art.get("poster") if isinstance(art, dict) else None
    if not isinstance(ref, str) or not ref or len(ref) > 8192 or not all(c.isprintable() for c in ref):
        return ""
    candidate = unquote(ref[8:-1] if ref.endswith("/") else ref[8:]) if ref.startswith("image://") else ref
    if not candidate or not all(c.isprintable() for c in candidate) or "|" in candidate:
        return ""
    if "://" not in candidate:
        image = ntpath.splitext(candidate)[-1].casefold() in (".jpg", ".jpeg", ".png", ".webp")
        return ref if image and file_path(candidate) and not candidate.startswith(("//", "\\" * 2)) else ""
    try:
        uri = urlsplit(candidate)
        if uri.scheme == "special" and uri.netloc in ("profile", "masterprofile", "home", "thumbnails"):
            return ref if not (uri.query or uri.fragment or ".." in unquote(uri.path).split("/")) else ""
        if (uri.scheme in ("smb", "nfs", "http", "https") and uri.hostname
                and uri.username is None and uri.password is None and not uri.query and not uri.fragment
                and "://" not in unquote(uri.path)):
            return ref
    except ValueError:
        pass
    return ""


@dataclass(frozen=True)
class FileView:
    name: str
    path: str
    parent: str
    fields: tuple
    comparable: bool  # Syntactic path support, not a prerequisite to compare rows.
    in_extras: bool = False
    status: int = 0
    artwork: str = dataclass_field(default="", repr=False)

    def pane(self, tr):
        fields = ([(32305, tr(self.status))] if self.status else []) + [(32217, shorten(self.parent, 94)), *self.fields]
        return "\n\n".join(f"{tr(label)}\n{value}" for label, value in fields)

    def column(self, side, tr):
        fields = [(32217, shorten(self.parent, 48)), *self.fields]
        heading = f"{side}  ·  {tr(32276)}" if self.in_extras else side
        return [heading, shorten(self.name, 44), *(f"{tr(label)}  ·  {value}" for label, value in fields)]

    def full(self, tr):
        lines = [self.name]
        if self.in_extras:
            lines.append(tr(32276))
        if self.status:
            lines.append(tr(self.status))
        lines.append(self.path or tr(32008))
        lines.extend(f"{tr(label)}  ·  {value}" for label, value in self.fields)
        return "\n".join(lines)


def make_file_view(path, raw, fallback, fields, unknown, *, status=0, artwork=""):
    safe = display_path(path)
    is_placeholder = safe in ("[unavailable path]", "[non-file Kodi path]")
    parent, name = ntpath.split("" if is_placeholder else safe)
    if "://" in safe:
        parent, name = unquote(parent), unquote(name)
    # Keep repeated spaces in the full path while preventing Kodi markup injection.
    full = safe.replace("[", "［").replace("]", "］")
    comparable = file_path(raw) is not None
    return FileView(plain(name or fallback) or unknown, full, plain(parent) or unknown, fields,
                    comparable, comparable and is_in_extras(raw), status, artwork)
