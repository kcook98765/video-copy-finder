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


def _shape(info):
    attrs = getattr(info, "st_file_attributes", None)
    if type(attrs) is not int or attrs <= 0:
        raise InspectionError("windows_metadata")
    mode = stat.S_IFMT(info.st_mode)
    if (attrs & _BLOCKED_ATTRIBUTES or getattr(info, "st_reparse_tag", 0)
            or mode not in (stat.S_IFDIR, stat.S_IFREG)):
        raise InspectionError("windows_unsafe")
    if bool(attrs & stat.FILE_ATTRIBUTE_DIRECTORY) != (mode == stat.S_IFDIR):
        raise InspectionError("windows_metadata")
    return mode, attrs


def _stamp(path, listing_info=None):
    # DirEntry contains the enumeration attributes, but its Windows volume and
    # file IDs are zero. Check those attributes before requesting fresh lstat metadata.
    if listing_info is not None:
        listed = _shape(listing_info)
    info = os.lstat(path.path)
    mode, attrs = _shape(info)
    if listing_info is not None and (listed != (mode, attrs) or info.st_mtime_ns != listing_info.st_mtime_ns
                                     or (mode == stat.S_IFREG and info.st_size != listing_info.st_size)):
        raise InspectionError("changed")
    if any(type(number) is not int or number <= 0 for number in (info.st_dev, info.st_ino)):
        raise InspectionError("windows_identity")
    return (info.st_size, info.st_dev, info.st_ino, mode, attrs, info.st_mtime_ns, info.st_ctime_ns,
            getattr(info, "st_birthtime_ns", None))


def _listed_component(parent, name, check):
    """Locate a single spelled component in a bounded parent listing."""
    listed = None
    folded = name.casefold()
    with os.scandir(parent.path) as listing:
        for index, item in enumerate(listing):
            check()
            if index == PREVIEW_LIMIT:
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


def _ancestry(path, check):
    current = folder_path(path.base)
    check()
    root = _stamp(current)
    if root[3] != stat.S_IFDIR:
        raise InspectionError("windows_unsafe")
    stamps = [root]
    ids = {root[1:3]}
    for name in path.parts:
        check()
        listed = _listed_component(current, name, check)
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


def inspect(path, limit, check, expected=None):
    before = _ancestry(path, check)
    if expected is not None and expected != before:
        raise InspectionError("changed")
    entries, names = [], set()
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
                if stamp[1] != before[0][1]:
                    raise InspectionError("windows_identity")
                kind = "directory" if stamp[3] == stat.S_IFDIR else "file"
                entries.append(Entry(item.name, item.name, kind, stamp))
        if before != _ancestry(path, check):
            reason = "changed"
    except InterruptedError:
        raise
    except InspectionError as error:
        reason = error.args[0]
    except OSError:
        reason = "unavailable"
    return before, tuple(sorted(entries, key=lambda entry: entry.name)), reason
