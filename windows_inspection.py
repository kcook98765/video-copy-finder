"""Path-based Windows metadata checks for the manual read-only tools."""
import os
import stat

from folder_inspection import Entry, InspectionError, PREVIEW_LIMIT, folder_path

# Windows can report placeholders even when a provider hides the reparse tag.
_RECALL_ON_OPEN = 0x00040000
_RECALL_ON_DATA_ACCESS = 0x00400000
_BLOCKED_ATTRIBUTES = (stat.FILE_ATTRIBUTE_REPARSE_POINT | stat.FILE_ATTRIBUTE_OFFLINE
                       | stat.FILE_ATTRIBUTE_DEVICE | stat.FILE_ATTRIBUTE_VIRTUAL
                       | _RECALL_ON_OPEN | _RECALL_ON_DATA_ACCESS)


def _checked_mode(attrs, tag):
    if type(attrs) is not int or attrs <= 0:
        raise InspectionError("windows_metadata")
    if attrs & _BLOCKED_ATTRIBUTES or tag:
        raise InspectionError("windows_unsafe")
    return stat.S_IFDIR if attrs & stat.FILE_ATTRIBUTE_DIRECTORY else stat.S_IFREG


def _shape(info):
    attrs = getattr(info, "st_file_attributes", None)
    mode = _checked_mode(attrs, getattr(info, "st_reparse_tag", 0))
    listed_mode = stat.S_IFMT(info.st_mode)
    if listed_mode not in (stat.S_IFDIR, stat.S_IFREG):
        raise InspectionError("windows_unsafe")
    if mode != listed_mode:
        raise InspectionError("windows_metadata")
    return mode, attrs


def _read_metadata(path):
    # Some non-Windows Kodi builds omit ctypes. Load it only on this inspection path.
    try:
        from windows_metadata import read_stamp
    except ImportError:
        raise InspectionError("windows_handle") from None
    return read_stamp(path, _checked_mode)


def _stamp(path, listing_info=None):
    # Inspect raw enumeration attributes before opening the metadata handle.
    if listing_info is not None:
        listed = _shape(listing_info)
    stamp = _read_metadata(path.path)
    size, volume, file_id, mode, attrs, mtime, _, _ = stamp
    if listing_info is not None:
        if listed != (mode, attrs) or mtime != listing_info.st_mtime_ns:
            raise InspectionError("changed")
        if mode == stat.S_IFREG:
            listed_size = listing_info.st_size
            if listed_size == 0:
                # Kodi's Windows enumeration can report zero for a nonempty file.
                # Reopen the metadata handle and compare the entire stamp, even for empty files.
                if _read_metadata(path.path) != stamp:
                    raise InspectionError("changed")
            elif listed_size != size:
                raise InspectionError("changed")
    if not volume or not any(file_id):
        raise InspectionError("windows_identity")
    return stamp


def _listed_component(parent, name, check, limit=PREVIEW_LIMIT):
    """Locate a single spelled component in a bounded parent listing."""
    listed = None
    folded = name.casefold()
    with os.scandir(parent.path) as listing:
        for index, item in enumerate(listing):
            check()
            if index == limit:
                raise InspectionError("windows_ancestor_limit")
            if item.name.casefold() != folded:
                continue
            if listed is not None or item.name != name:
                raise InspectionError("windows_name")
            listed = item.stat(follow_symlinks=False)
            _shape(listed)
    if listed is None:
        raise InspectionError("windows_name")
    return listed


def _ancestry(path, check, limit=PREVIEW_LIMIT):
    current = folder_path(path.base)
    check()
    root = _stamp(current)
    if root[3] != stat.S_IFDIR:
        raise InspectionError("windows_unsafe")
    stamps = [root]
    ids = {root[1:3]}
    for name in path.parts:
        check()
        listed = _listed_component(current, name, check, limit)
        current = current.child(name)
        stamp = _stamp(current, listed)
        if stamp[3] != stat.S_IFDIR:
            raise InspectionError("windows_unsafe")
        if stamp[1] != root[1] or stamp[1:3] in ids:
            raise InspectionError("windows_identity")
        stamps.append(stamp)
        ids.add(stamp[1:3])
    return tuple(stamps)


def ancestry(path, check):
    before = _ancestry(path, check)
    if before != _ancestry(path, check):
        raise InspectionError("changed")
    return tuple(stamp[1:3] for stamp in before)


def _recheck_ancestry(path, expected, check):
    """Revalidate the exact names and stamps obtained from complete parent snapshots."""
    current = folder_path(path.base)
    if len(expected) != len(path.parts) + 1:
        raise InspectionError("changed")
    for index, stamp in enumerate(expected):
        check()
        if index:
            current = current.child(path.parts[index - 1])
        # Each name was already checked for ambiguity in its stable parent listing.
        # Compare parent stamps before descending; directory changes invalidate the guard.
        if stamp[3] != stat.S_IFDIR or _stamp(current) != stamp:
            raise InspectionError("changed")
    return expected


def inspect(path, limit, check, expected=None, *, ancestor_limit=PREVIEW_LIMIT):
    def read_ancestry():
        if expected is not None and ancestor_limit != PREVIEW_LIMIT:
            return _recheck_ancestry(path, expected, check)
        return _ancestry(path, check, ancestor_limit)

    before = read_ancestry()
    if expected is not None and expected != before:
        raise InspectionError("changed")
    entries, names = [], set()
    ancestors = {stamp[1:3] for stamp in before}
    identities = {}
    reason = ""
    try:
        with os.scandir(path.path) as listing:
            for item in listing:
                check()
                if len(entries) >= limit:
                    reason = "limit"
                    break
                child = path.child(item.name)
                key = path.key(item.name)
                if key in names:
                    reason = "ambiguous"
                    break
                names.add(key)
                stamp = _stamp(child, item.stat(follow_symlinks=False))
                identity = stamp[1:3]
                kind = "directory" if stamp[3] == stat.S_IFDIR else "file"
                prior = identities.get(identity)
                if (stamp[1] != before[0][1] or identity in ancestors
                        or (prior and (prior != "file" or kind != "file"))):
                    raise InspectionError("windows_identity")
                identities[identity] = kind  # Multiple regular-file names may be hard links.
                entries.append(Entry(item.name, item.name, kind, stamp))
        if before != read_ancestry():
            reason = "changed"
    except InterruptedError:
        raise
    except InspectionError as error:
        reason = error.args[0]
    except OSError:
        reason = "unavailable"
    return before, tuple(sorted(entries, key=lambda entry: entry.name)), reason


def selected_file_status(path, *, max_size=None):
    """Read one selected item's mode only after confirming its local ancestry."""
    try:
        from ctypes import windll
    except ImportError:
        raise InspectionError("windows_handle") from None
    if windll.kernel32.GetDriveTypeW(path.base) != 3:  # DRIVE_FIXED
        raise InspectionError("windows_unsafe")
    parent = path.parent()
    before = ancestry(parent, lambda: None)
    try:
        listed = os.lstat(path.path)
    except FileNotFoundError:
        mode = None
    else:
        size, _, _, mode, *_ = _stamp(path, listed)
        if max_size is not None and mode == stat.S_IFREG and not 0 < size <= max_size:
            raise InspectionError("windows_unsafe")
    if ancestry(parent, lambda: None) != before:
        raise InspectionError("changed")
    return mode
