"""Display-only file data derived from the current scan."""
from dataclasses import dataclass, replace
import ntpath
import os
import re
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
        if os.name != "nt" or parsed.base.startswith("\\" * 2):
            return UNVERIFIED
        # The Windows adapter checks reparse, offline and non-disk attributes.
        from windows_inspection import selected_file_status
        try:
            mode = selected_file_status(parsed, max_size=max_size)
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


IMAGE_EXTENSIONS = (".jpg", ".jpeg", ".png", ".webp")
MAX_ART_BYTES = 16 * 1024 * 1024
_CACHED_IMAGE = re.compile(r"[0-9a-f]/[0-9a-f]{8}\.(?:jpg|jpeg|png|webp)", re.I)


def sidecar_poster(raw):
    """Use a unique file-specific poster or thumb, without guessing shared folder art."""
    parsed = file_path(raw)
    if parsed is None or parsed.remote:
        return ""
    stem, extension = os.path.splitext(parsed.path)
    if not stem or not extension:
        return ""
    for role in ("poster", "thumb"):
        candidates = [stem + "-" + role + ext for ext in IMAGE_EXTENSIONS]
        matches = [p for p in candidates if file_status(p, verify=True, max_size=MAX_ART_BYTES) == AVAILABLE]
        if len(matches) == 1:
            return matches[0]
    return ""


def artwork_refs(row):
    art = row.get("art")
    art = art if isinstance(art, dict) else {}
    refs = (art.get("poster"), art.get("thumb"), row.get("thumbnail"))
    return tuple(dict.fromkeys(ref for ref in refs if isinstance(ref, str)
                               and 0 < len(ref) <= 8192 and ref.isprintable()))


def compare_artwork(refs, raw, translate, cache_lookup):
    """Resolve only an existing local image or Kodi's local copy of assigned artwork."""
    def local_image(path):
        parsed = file_path(path)
        if (parsed is None or parsed.remote or path.startswith(("//", "\\\\")) or
                ntpath.splitext(path)[1].casefold() not in IMAGE_EXTENSIONS):
            return ""
        return path if file_status(path, verify=True, max_size=MAX_ART_BYTES) == AVAILABLE else ""

    for ref in refs:
        candidate = unquote(ref[8:].partition("/")[0]) if ref.startswith("image://") else ref
        if not candidate.isprintable() or "|" in candidate:
            continue
        if ref.startswith("image://video@"):
            # Kodi can already have a generated thumb. Only the cache file is eligible.
            candidate = ref
        if "://" not in candidate:
            image = local_image(candidate)
        else:
            try:
                uri = urlsplit(candidate)
                if uri.scheme == "special" and uri.netloc in ("profile", "masterprofile", "home", "thumbnails"):
                    # Translate the Kodi alias, then check the resulting ordinary path.
                    if uri.query or uri.fragment or ".." in unquote(uri.path).split("/"):
                        continue
                    image = local_image(translate(candidate))
                elif (uri.scheme in ("smb", "nfs", "http", "https") and uri.hostname
                      or ref.startswith("image://video@")):
                    cached = cache_lookup(ref, candidate)
                    image = local_image(translate(cached)) if cached else ""
                else:
                    continue
            except (AttributeError, OSError, RuntimeError, ValueError):
                continue
        if image:
            return image
    return sidecar_poster(raw)


def cached_artwork_path(ref, candidate, rpc):
    # Kodi versions can store a wrapped URL or the original image URL.
    keys = tuple(dict.fromkeys((ref, candidate)))
    rules = [{"field": "url", "operator": "is", "value": key} for key in keys]
    result = rpc("Textures.GetTextures", {"properties": ["url", "cachedurl"],
                                          "filter": rules[0] if len(rules) == 1 else {"or": rules}})
    rows = result.get("textures")
    if isinstance(rows, list):
        for key in keys:
            for row in rows:
                if isinstance(row, dict) and row.get("url") == key:
                    cached = row.get("cachedurl")
                    if isinstance(cached, str) and _CACHED_IMAGE.fullmatch(cached):
                        return "special://thumbnails/" + cached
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

    def with_size(self, size, status):
        return replace(self, fields=((32218, size), *self.fields[1:]), status=status)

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


def make_file_view(path, raw, fallback, fields, unknown, *, status=0):
    safe = display_path(path)
    is_placeholder = safe in ("[unavailable path]", "[non-file Kodi path]")
    parent, name = ntpath.split("" if is_placeholder else safe)
    if "://" in safe:
        parent, name = unquote(parent), unquote(name)
    # Keep repeated spaces in the full path while preventing Kodi markup injection.
    full = safe.replace("[", "［").replace("]", "］")
    comparable = file_path(raw) is not None
    return FileView(plain(name or fallback) or unknown, full, plain(parent) or unknown, fields,
                    comparable, comparable and is_in_extras(raw), status)
