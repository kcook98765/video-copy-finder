"""Bounded metadata-only inspections for cleanup, health and holding previews."""
from bisect import bisect_right
from collections import Counter
from dataclasses import dataclass, field
import ntpath
import os
import re
from typing import Optional
from urllib.parse import quote, unquote, urlsplit, urlunsplit

from full_scan import VIDEO
from paths import display_path

PREVIEW_LIMIT = 256
HEALTH_LIMIT = 4096
HEALTH_DEPTH = 16
TOP = 20
BYTES_PER_MB = 1_000_000
ART_ROLES = ("poster", "fanart", "thumb", "other", "legacy_tbn")
LEGACY_ART_EXTENSION = ".tbn"
ART_ROLE = re.compile(r"(?:^|-)(poster|fanart|thumb)(?:-?\d+)?$")
ART = frozenset({".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp", ".tif", ".tiff", ".avif"})
SUB = frozenset({".srt", ".ass", ".ssa", ".sub", ".idx", ".vtt", ".smi", ".sup"})
ART_NAMES = frozenset({"art", "poster", "fanart", "thumb", "landscape", "banner", "clearart",
                       "clearlogo", "discart", "folder", "cover", "backdrop", "logo", "keyart"})
GENERIC = ART_NAMES | {"movie", "tvshow", "season", "subtitle", "subtitles", "default"}
EXTRAS = re.compile(r"(?:^|[ ._-])(?:extras?|featurettes?|trailers?|behind[ ._-]the[ ._-]scenes)(?:$|[ ._-])")
SHARED = re.compile(r"(?:season[ ._-]*\d+|(?:english|forced|commentary|subtitles?)(?:[ ._-].*)?)")
ART_SUFFIX = re.compile(r"-(?:" + "|".join(sorted(ART_NAMES)) + r")$")
SUB_SUFFIX = re.compile(r"(?:\.(?:forced|sdh|cc|[a-z]{2,3})){1,3}$")
WINDOWS_DEVICE = re.compile(r"(?:CON|PRN|AUX|NUL|CONIN\$|CONOUT\$|(?:COM|LPT)[1-9¹²³])", re.I)


class InspectionError(OSError):
    """Carry a fixed reason code. Never include a native exception or raw path."""


def network_name(name):
    if not isinstance(name, str) or len(name) > 1024:
        raise InspectionError("unsafe")
    decoded = unquote(name)
    nested = unquote(decoded)
    if (nested in ("", ".", "..") or set(nested) & set("/\\?#|")
            or not all(c.isprintable() for c in nested)):
        raise InspectionError("unsafe")
    return decoded


def _windows_component(name):
    return (bool(name) and name not in (".", "..") and not set(name) & set('/\\:*?"<>|')
            and not name.endswith((" ", ".")) and all(c.isprintable() for c in name)
            and len(name.encode("utf-16-le")) <= 510
            and not WINDOWS_DEVICE.fullmatch(name.split(".", 1)[0].rstrip(" ")))


def _without_trailing_separator(value, separator):
    # Python 3.8 has no str.removesuffix. Remove only one separator.
    return value[:-1] if value.endswith(separator) else value


@dataclass(frozen=True)
class FolderPath:
    base: str = field(repr=False)
    parts: tuple
    raw_parts: tuple = field(repr=False)
    namespace: tuple
    fold: bool = False

    @property
    def path(self):
        if self.remote:
            return self.base + "/".join(self.raw_parts)
        sep = "\\" if self.fold else "/"
        return self.base + sep.join(self.raw_parts)

    @property
    def remote(self):
        return self.namespace[0] in ("smb", "nfs")

    @property
    def windows(self):
        return self.namespace[0] == "windows"

    def key(self, name):
        return name.casefold() if self.fold else name

    def relative_to(self, parent):
        prefix = tuple(map(self.key, parent.parts))
        if self.namespace == parent.namespace and tuple(map(self.key, self.parts[:len(prefix)])) == prefix:
            return self.parts[len(prefix):]
        return None

    def parent(self):
        return FolderPath(self.base, self.parts[:-1], self.raw_parts[:-1], self.namespace, self.fold)

    def child(self, name, raw=None):
        if len(name) > 1024 or not all(c.isprintable() for c in name):
            raise InspectionError("unsafe")
        if self.remote:
            raw = quote(name, safe="") if raw is None else raw
            if network_name(raw) != name:
                raise InspectionError("unsafe")
        elif (name in ("", ".", "..") or "/" in name
              or (self.windows and (not _windows_component(name) or raw not in (None, name)))):
            raise InspectionError("unsafe")
        child = FolderPath(self.base, self.parts + (name,), self.raw_parts + (raw or name,),
                           self.namespace, self.fold)
        if self.windows and len(child.path.encode("utf-16-le")) > 518:
            # Only ordinary Win32 paths. Refuse extended/device namespaces and long-path aliases.
            raise InspectionError("unsafe")
        return child


def folder_path(value):
    """Separate credentials for I/O from component identity and display."""
    if not value or not isinstance(value, str) or len(value) > 8192 or not all(c.isprintable() for c in value):
        raise InspectionError("unsafe")
    if "://" in value:
        try:
            u = urlsplit(value)
            if (u.scheme not in ("smb", "nfs") or u.query or u.fragment or "|" in value
                    or not u.hostname or not u.path.startswith("/") or display_path(value).startswith("[")):
                raise InspectionError("unsafe")
            raw = tuple(_without_trailing_separator(u.path[1:], "/").split("/"))
            parts = tuple(map(network_name, raw))
            host = u.hostname.casefold().rstrip(".")
            port = u.port or (445 if u.scheme == "smb" else 2049)
            return FolderPath(urlunsplit((u.scheme, u.netloc, "/", "", "")), parts, raw,
                              (u.scheme, host, port), u.scheme == "smb")
        except ValueError:
            raise InspectionError("unsafe") from None
    if re.match(r"^(?:[A-Za-z]:[\\/]|\\\\|//)", value):
        normalized = value.replace("/", "\\")
        drive, tail = ntpath.splitdrive(normalized)
        if drive.startswith("\\\\"):
            share = drive[2:].split("\\")
            if (len(share) != 2 or not all(map(_windows_component, share))
                    or "@" in share[0] or share[1].casefold() in {"ipc$", "pipe", "mailslot"}):
                raise InspectionError("unsafe")
        elif not re.fullmatch(r"[A-Za-z]:", drive):
            raise InspectionError("unsafe")
        base = drive + "\\"
        if len(normalized.encode("utf-16-le")) > 518 or len(base.encode("utf-16-le")) > 518:
            raise InspectionError("unsafe")
        path = FolderPath(base, (), (), ("windows", drive.casefold()), True)
        tail = tail[1:] if tail.startswith("\\") else tail
        # A single trailing separator is fine, while empty interior components are ambiguous.
        if tail == "\\":
            raise InspectionError("unsafe")
        for part in _without_trailing_separator(tail, "\\").split("\\") if tail else ():
            path = path.child(part)
        return path
    if value.startswith("/") and not value.startswith("//"):
        raw = tuple(_without_trailing_separator(value[1:], "/").split("/")) if value != "/" else ()
        if any(part in ("", ".", "..") for part in raw):
            raise InspectionError("unsafe")
        return FolderPath("/", raw, raw, ("local",))
    raise InspectionError("unsafe")


@dataclass(frozen=True)
class Entry:
    name: str
    raw: str
    kind: str
    signature: tuple

    @property
    def size(self):
        return self.signature[0]


@dataclass(frozen=True)
class Snapshot:
    entries: tuple = ()
    state: str = "complete"
    reason: str = ""
    stamp: tuple = ()


def stable_folder(path, io, limit, check=lambda: None, *, expected=None, ancestor_limit=None):
    """Compare two bounded snapshots. Retain observations separately from status."""
    first = ()
    try:
        check()
        guard = {"expected": expected} if expected is not None else {}
        if ancestor_limit is not None:
            guard["ancestor_limit"] = ancestor_limit
        stamp, first, reason = io.inspect(path, limit, check, **guard)
        check()
        if reason and reason != "visibility":
            return Snapshot(first, "truncated" if reason == "limit" else "partial", reason)
        after, second, after_reason = io.inspect(path, limit, check, **guard)
        check()
        if after_reason and after_reason != "visibility":
            return Snapshot(first, "truncated" if after_reason == "limit" else "partial", after_reason)
        if stamp != after or first != second or reason != after_reason:
            return Snapshot(first, "partial", "changed")
        if reason == "visibility":
            return Snapshot(first, "partial", reason, stamp)
        return Snapshot(first, stamp=stamp)
    except InterruptedError:
        raise
    except InspectionError as error:
        return Snapshot(first, "partial" if first else "unverified", error.args[0])
    except (OSError, RuntimeError, ValueError):
        return Snapshot(first, "partial" if first else "unverified", "unavailable")


def find_entry(snapshot, path, name):
    return next((e for e in snapshot.entries if path.key(e.name) == path.key(name)), None)


def candidate_folder(path, io, check=lambda: None):
    if not path.parts or (path.remote and len(path.parts) < 2):
        return Snapshot(state="unverified", reason="unsafe")
    parent = path.parent()
    snapshot = stable_folder(parent, io, PREVIEW_LIMIT, check)
    if snapshot.state == "complete":
        entry = find_entry(snapshot, parent, path.parts[-1])
        if not entry or entry.kind != "file":
            return Snapshot(snapshot.entries, "partial", "candidate")
        if path.windows and entry.name != path.parts[-1]:
            return Snapshot(snapshot.entries, "partial", "windows_name")
    return snapshot


def entry_category(entry):
    extra = bool(EXTRAS.search(entry.name.casefold()))
    if entry.kind == "directory":
        return "extra_dirs" if extra else "directories"
    if entry.kind != "file":
        return "unknown"
    ext = os.path.splitext(entry.name)[1].lower()
    if ext in SUB:
        return "subtitles"
    if ext == ".nfo":
        return "nfo"
    if ext in ART:
        return "art"
    if extra:
        return "extras"
    if ext in VIDEO:
        return "videos"
    return "unknown"


def _sidecars(entries, path):
    videos = set()
    sidecars = []
    uncertain_context = False
    for entry in entries:
        stem, ext = os.path.splitext(entry.name.casefold())
        if entry.kind == "file" and ext in VIDEO:
            videos.add(stem)
        elif entry_category(entry) in ("art", "nfo", "subtitles"):
            sidecars.append((entry, stem, ext))
        else:
            uncertain_context = True
    for entry, stem, ext in sidecars:
        base = stem
        if ext in SUB:
            base = SUB_SUFFIX.sub("", stem)
        elif ext in ART:
            base = ART_SUFFIX.sub("", stem)
        if stem in GENERIC or base in GENERIC or not base or SHARED.fullmatch(base):
            bucket = "uncertain"
        elif (base in videos or stem in videos
              or any(stem.startswith(video + ".") or stem.startswith(video + "-") for video in videos)):
            continue
        elif (not videos or uncertain_context or len(re.findall(r"[\w]+", base)) < 2
              or any(base.startswith(v) or v.startswith(base) for v in videos)):
            bucket = "uncertain"
        else:
            bucket = "likely"
        yield bucket, (entry.size, display_path(path.child(entry.name, entry.raw).path))


@dataclass(frozen=True)
class HealthArtwork:
    size: int
    label: str
    name: str
    path: FolderPath = field(repr=False)
    signature: tuple = field(repr=False)
    ancestry: tuple = field(repr=False)


@dataclass
class HealthFolder:
    label: str
    parent: Optional[int]
    state: str
    reason: str
    size: int = 0
    art_size: int = 0
    media: int = 0
    roles: Counter = field(default_factory=Counter)


def artwork_role(name):
    match = ART_ROLE.search(os.path.splitext(name.casefold())[0])
    return match.group(1) if match else "other"


def folder_health(root, io, cancelled=lambda: False, update=lambda *_: None, *,
                  max_entries=HEALTH_LIMIT, max_depth=HEALTH_DEPTH, hints=False, recursive=True):
    """Stack and report memory grow only with the accepted entry budget."""
    max_depth = max_depth if recursive else 0
    remaining = max_entries
    todo = [(root, 0, None, None)]
    folders = []
    artwork = []
    roles = Counter()
    warnings = []
    sidecars = {"likely": [], "uncertain": []}
    state = "complete"
    visited = 0
    complete = 0

    def check():
        if cancelled():
            raise InterruptedError

    try:
        while todo:
            check()
            path, depth, parent, expected = todo.pop()
            label = display_path(path.path)
            if remaining <= 0:
                warnings.append((label, "limit"))
                break
            remaining -= 1  # Also bound work on empty, unsafe or inaccessible folders.
            update(max_entries - remaining, max_entries)
            if depth > max_depth:
                warnings.append((label, "depth"))
                continue
            visited += 1
            snapshot = stable_folder(path, io, remaining, check, expected=expected,
                                     ancestor_limit=HEALTH_LIMIT if path.windows else None)
            remaining -= len(snapshot.entries)
            if snapshot.state == "complete":
                complete += 1
            else:
                warnings.append((label, snapshot.reason))
            ancestry = snapshot.stamp[0] if snapshot.stamp and not (path.remote or path.windows) else ()
            index = len(folders)
            folder = HealthFolder(label, parent, snapshot.state, snapshot.reason)
            folders.append(folder)
            for entry in snapshot.entries:
                child = path.child(entry.name, entry.raw)
                if entry.kind == "directory":
                    if not recursive or (snapshot.state != "complete" and snapshot.reason != "visibility"):
                        continue  # Retain direct observations; do not descend into an unverified listing.
                    guard = (*snapshot.stamp, entry.signature) if path.windows else None
                    todo.append((child, depth + 1, index, guard))
                else:
                    folder.size += entry.size
                    if entry.kind == "file" and os.path.splitext(entry.name)[1].casefold() in VIDEO:
                        folder.media += 1
                    # Legacy thumbnails are an inventory observation only, not sidecar or preview evidence.
                    legacy = (entry.kind == "file" and
                              os.path.splitext(entry.name)[1].casefold() == LEGACY_ART_EXTENSION)
                    if legacy or entry_category(entry) == "art":
                        folder.art_size += entry.size
                        role = "legacy_tbn" if legacy else artwork_role(entry.name)
                        folder.roles[role] += 1
                        roles[role] += 1
                        artwork.append(HealthArtwork(entry.size, display_path(child.path), entry.name,
                                                      child, entry.signature, ancestry))
            if hints and not (path.remote or path.windows):
                for kind, finding in _sidecars(snapshot.entries, path):
                    sidecars[kind].append(finding)
    except InterruptedError:
        state = "cancelled"
    except InspectionError as error:
        warnings.append((label, error.args[0]))
    if state != "cancelled" and warnings:
        state = "truncated" if any(reason in ("limit", "depth") for _, reason in warnings) else "partial"
    ranked = [(folder.size, folder.art_size, folder.label) for folder in folders]
    for index in reversed(range(len(folders))):
        parent = folders[index].parent
        if parent is not None:
            size, art, _ = ranked[index]
            total, total_art, label = ranked[parent]
            ranked[parent] = (total + size, total_art + art, label)
    art_rows = tuple(sorted(artwork, key=lambda row: (-row.size, row.label)))
    return {"state": state, "art": [(row.size, row.label) for row in art_rows[:TOP]],
            "art_rows": art_rows, "art_sizes": tuple(row.size for row in reversed(art_rows)),
            "scan_counts": (visited, complete, max_entries - remaining, max_entries, max_depth),
            "recursive": recursive, "roles": roles, "folder_rows": tuple(folders),
            "root_art_size": ranked[0][1] if ranked and folders[0].state != "unverified" else None,
            "folders": sorted(ranked, reverse=True)[:TOP],
            "art_folders": sorted(ranked, key=lambda row: (row[1], row[0], row[2]), reverse=True)[:TOP],
            "counts": (len(artwork), sum(folder.state != "unverified" for folder in folders)),
            "sidecars": {kind: sorted(items, reverse=True)[:TOP] if state == "complete" else []
                         for kind, items in sidecars.items()},
            "sidecar_counts": {kind: len(items) if state == "complete" else 0 for kind, items in sidecars.items()},
            "warnings": warnings[:TOP], "warning_count": len(warnings),
            "warning_summary": dict(Counter(reason for _, reason in warnings))}


def artwork_over(result, minimum_mb):
    """Count every observed match and return only the bounded largest examples."""
    threshold = minimum_mb * BYTES_PER_MB
    sizes = result["art_sizes"]
    count = len(sizes) - bisect_right(sizes, threshold)
    rows = [(size, path) for size, path in result["art"] if size > threshold]
    return count, rows


def overlap(a, b):
    return a.relative_to(b) is not None or b.relative_to(a) is not None


def holding_preview(candidate, mappings, media_roots, io, check=lambda: None):
    matches = [(source, target, rel) for source, target in mappings
               if (rel := candidate.relative_to(source))]
    matches.sort(key=lambda match: len(match[0].parts), reverse=True)
    if not matches:
        return "unmapped", None
    source, target, relative = matches[0]
    if len(matches) > 1 and len(matches[1][0].parts) == len(source.parts):
        return "ambiguous", None
    dest = target
    try:
        for part in relative:
            dest = dest.child(part)
    except InspectionError:
        return "unknown", None
    try:
        roots = [candidate.parent(), *(s for s, _ in mappings)]
        unknown_roots = False
        for root in media_roots:
            try:
                roots.append(folder_path(root))
            except InspectionError:
                unknown_roots = True
        if any(overlap(root, target) for root in roots):
            return "overlap", dest
        windows_involved = target.windows or any(root.windows for root in roots)
        if not target.remote:
            target_ids = io.local_ancestry(target, check) if target.windows else io.local_ancestry(target)
            for root in roots:
                if root.remote:
                    continue
                if (root.windows or target.windows) and root.namespace != target.namespace:
                    # Volume serials/file indices from distinct Windows namespaces are not comparable.
                    continue
                try:
                    media_ids = io.local_ancestry(root, check) if root.windows else io.local_ancestry(root)
                except InterruptedError:
                    raise
                except OSError:
                    unknown_roots = True
                    continue
                if media_ids[-1] in target_ids or target_ids[-1] in media_ids:
                    return "overlap", dest
    except InterruptedError:
        raise
    except InspectionError as error:
        reason = error.args[0]
        return (reason if reason.startswith("windows_") else "unknown"), dest
    except (OSError, RuntimeError, ValueError):
        return "unknown", dest
    if len(relative) > HEALTH_DEPTH:
        return "unknown", dest
    current, expected = target, None
    observed = []
    budget = HEALTH_LIMIT
    status = "unknown"
    for index, part in enumerate(relative):
        if budget <= 0:
            return "unknown", dest
        limit = min(PREVIEW_LIMIT, budget)
        snapshot = stable_folder(current, io, limit, check, expected=expected)
        if snapshot.state != "complete":
            reason = snapshot.reason
            return (reason if current.windows and reason else "unknown"), dest
        budget -= len(snapshot.entries) + 1
        observed.append((current, snapshot, limit))
        entry = find_entry(snapshot, current, part)
        if not entry:
            if any(item.name.casefold() == part.casefold() for item in snapshot.entries):
                return "unknown", dest
            status = "not_listed"
            break
        if current.windows and entry.name != part:
            return "windows_alias", dest
        if entry.kind != "directory" or index == len(relative) - 1:
            status = "conflict"
            break
        expected = (*snapshot.stamp, entry.signature) if current.windows else None
        current = current.child(entry.name, entry.raw)
    # Check all observed prefixes again, including the target root, before reporting.
    for path, snapshot, limit in reversed(observed):
        guard = snapshot.stamp if path.windows else None
        if stable_folder(path, io, limit, check, expected=guard) != snapshot:
            return "unknown", dest
    if status == "not_listed" and windows_involved:
        return "windows_alias", dest
    return ("unknown" if unknown_roots and status != "conflict" else status), dest
