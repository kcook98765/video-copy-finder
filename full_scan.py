"""Read-only duplicate-byte scanner; I/O is supplied by the platform adapter."""
from collections import defaultdict
from hashlib import sha256
from pathlib import PurePosixPath

from paths import display_path
from filename_hints import find_hints

VIDEO = frozenset({".mkv", ".mp4", ".m4v", ".avi", ".mov", ".ts", ".m2ts",
                   ".webm", ".mpeg", ".mpg", ".wmv", ".vob", ".flv", ".ogv", ".iso"})
BLOCK = 1024 * 1024


def scan_files(roots, io, cancelled=lambda: False, update=lambda *_: None,
               max_entries=100_000, max_depth=40, *, review_paths=None, review_signatures=None):
    """Adapter: listdir(path) -> (directories, files) of child paths,
    signature(path) -> (size, change markers...), open(path) -> binary reader.
    An unknown/unreadable path must raise OSError, not simulate a zero-byte file.
    """
    sizes = defaultdict(list)
    groups = []
    entries = []
    warnings = []
    warning_count = 0
    seen = set()
    visited = 0
    found = 0
    hashed = 0
    read_bytes = 0
    todo = [(root, 0, True) for root in reversed(tuple(roots))]

    def warn(path, reason):
        nonlocal warning_count
        warning_count += 1
        if len(warnings) < 200:
            warnings.append((display_path(path), reason))

    def check():
        if cancelled():
            raise InterruptedError

    outcome = "complete"
    try:
        while todo:
            check()
            path, depth, directory = todo.pop()
            if path in seen:
                continue
            seen.add(path)
            visited += 1
            if visited > max_entries:
                warn(path, "entry_limit")
                break
            if visited == 1 or visited % 32 == 0:
                update("inventory", visited, 0)
            if directory:
                if depth > max_depth:
                    warn(path, "depth_limit")
                    continue
                try:
                    dirs, files = io.listdir(path)
                except OSError:
                    warn(path, "unavailable_folder")
                    continue
                todo.extend((f, depth, False) for f in reversed(sorted(files)))
                todo.extend((d, depth + 1, True) for d in reversed(sorted(dirs)))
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
                            if not chunk:
                                break
                            if not isinstance(chunk, bytes):
                                raise OSError
                            count += len(chunk)
                            read_bytes += len(chunk)
                            digest.update(chunk)
                            if count > size:
                                break
                    if count != size or io.signature(path) != original:
                        warn(path, "changed_or_incomplete")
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
                    paths = [display_path(path) for path, _ in verified]
                    groups.append({"size": size, "sha256": digest, "paths": paths})
                    if review_signatures is not None:
                        review_signatures.update(verified)
    except InterruptedError:
        outcome = "cancelled"
    if outcome == "complete" and warning_count:
        outcome = "partial"
    groups.sort(key=lambda g: (-g["size"], g["paths"]))
    return {"state": outcome, "groups": groups,
            "possible": find_hints(entries, groups), "found": found, "hashed": hashed,
            "read_bytes": read_bytes, "warning_count": warning_count, "warnings": warnings}
