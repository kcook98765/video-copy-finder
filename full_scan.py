"""Read-only duplicate-byte scanner; I/O is supplied by the platform adapter."""
from collections import defaultdict
from hashlib import sha256
from pathlib import PurePosixPath

from paths import display_path, is_extras_folder as _extras_folder, scan_path_identity
from filename_hints import find_hints

VIDEO = frozenset({".mkv", ".mp4", ".m4v", ".avi", ".mov", ".ts", ".m2ts",
                   ".webm", ".mpeg", ".mpg", ".wmv", ".vob", ".flv", ".ogv", ".iso"})
BLOCK = 1024 * 1024


class DirectoryLimit(OSError):
    """The listing cannot fit within the scanner's remaining entry budget."""


class UnverifiedDirectory(OSError):
    """The provider could not distinguish an empty directory from a failed listing."""


def scan_files(roots, io, cancelled=lambda: False, update=lambda *_: None,
               max_entries=100_000, max_depth=40, *, review_paths=None, review_signatures=None,
               skip_extras=False):
    """Adapter: listdir(path, limit=..., check=...) -> (directories, files) of child paths,
    signature(path) -> (size, change markers...), open(path) -> binary reader.
    An unknown/unreadable path must raise OSError, not simulate a zero-byte file.
    """
    sizes = defaultdict(list)
    groups = []
    pending_groups = []
    entries = []
    warnings = []
    warning_count = 0
    seen = set()
    extras_skipped = set()
    visited = 0
    found = 0
    hashed = 0
    read_bytes = 0
    root_paths = {}
    for path in roots:
        root_paths.setdefault(scan_path_identity(path), path)
    roots = tuple(root_paths.values())
    selected_roots = set(root_paths)
    todo = [(root, 0, True) for root in reversed(roots[:max_entries])]

    def warn(path, reason):
        nonlocal warning_count
        warning_count += 1
        if len(warnings) < 200:
            warnings.append((display_path(path), reason))

    def check():
        if cancelled():
            raise InterruptedError

    outcome = "complete"
    if len(roots) > max_entries:
        warn(roots[max_entries], "entry_limit")
    try:
        check()
        while todo:
            check()
            path, depth, directory = todo.pop()
            identity = scan_path_identity(path)
            if identity in seen:
                continue
            seen.add(identity)
            visited += 1
            if visited == 1 or visited % 32 == 0:
                update("inventory", visited, 0)
            if directory:
                if depth > max_depth:
                    warn(path, "depth_limit")
                    continue
                try:
                    remaining = max_entries - visited - len(todo)
                    dirs, files = io.listdir(path, limit=remaining, check=check)
                    check()
                    if len(dirs) + len(files) > remaining:
                        raise DirectoryLimit
                except InterruptedError:
                    raise
                except DirectoryLimit:
                    warn(path, "entry_limit")
                    break
                except UnverifiedDirectory:
                    warn(path, "unverified_folder")
                    continue
                except OSError:
                    warn(path, "unavailable_folder")
                    continue
                todo.extend((f, depth, False) for f in reversed(sorted(files)))
                for d in reversed(sorted(dirs)):
                    if skip_extras and scan_path_identity(d) not in selected_roots and _extras_folder(d):
                        extras_skipped.add(d)
                        continue
                    todo.append((d, depth + 1, True))
                continue
            if PurePosixPath(path.split("?", 1)[0]).suffix.lower() not in VIDEO:
                continue
            found += 1
            try:
                sig = io.signature(path)
                if not isinstance(sig[0], int) or sig[0] <= 0:
                    raise OSError
            except OSError:
                warn(path, "unreadable_file")
                continue
            sizes[sig[0]].append((path, sig))
            shown = display_path(path)
            entries.append((shown, sig[0]))
            if review_paths is not None and review_paths.setdefault(shown, path) != path:
                # Distinct I/O paths can redact to the same result label. Never guess.
                review_paths[shown] = None

        candidates = sum(len(b) for b in sizes.values() if len(b) > 1)
        for size, bucket in sorted(sizes.items()):
            if len(bucket) < 2:
                continue
            matches = defaultdict(list)
            for path, original in sorted(bucket):
                check()
                digest = sha256()
                count = 0
                try:
                    if io.signature(path) != original:
                        warn(path, "changed_file")
                        continue
                    with io.open(path) as f:
                        while True:
                            check()
                            chunk = f.read(BLOCK)
                            check()
                            if not chunk:
                                break
                            if not isinstance(chunk, bytes):
                                raise OSError
                            count += len(chunk)
                            read_bytes += len(chunk)
                            digest.update(chunk)
                            if count > size:
                                break
                    final = io.signature(path)
                    check()
                    if final != original:
                        warn(path, "changed_file")
                        continue
                    if count != size:
                        warn(path, "unverified_read")
                        continue
                except InterruptedError:
                    raise
                except OSError:
                    warn(path, "read_failed")
                    continue
                hashed += 1
                update("hash", hashed, candidates)
                matches[digest.hexdigest()].append((path, original))
            for digest, verified in sorted(matches.items()):
                if len(verified) > 1:
                    pending_groups.append((size, digest, verified))

        # A file may change after its own hash check while another group is read.
        # Recheck candidates before emitting them; this is not an atomic snapshot.
        for size, digest, verified in pending_groups:
            stable = []
            for path, original in verified:
                check()
                try:
                    current = io.signature(path)
                except InterruptedError:
                    raise
                except OSError:
                    warn(path, "read_failed")
                    continue
                check()
                if current != original:
                    warn(path, "changed_file")
                    continue
                stable.append((path, original))
            if len(stable) >= 2:
                groups.append({"size": size, "sha256": digest,
                               "paths": [display_path(path) for path, _ in stable]})
                if review_signatures is not None:
                    review_signatures.update(stable)
        check()
    except InterruptedError:
        outcome = "cancelled"
    if outcome == "complete" and warning_count:
        outcome = "partial"
    groups.sort(key=lambda g: (-g["size"], g["paths"]))
    return {"state": outcome, "groups": groups,
            "possible": find_hints(entries, groups), "found": found, "hashed": hashed,
            "read_bytes": read_bytes, "warning_count": warning_count, "warnings": warnings,
            "extras_skipped": len(extras_skipped)}
