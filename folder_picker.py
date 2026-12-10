"""Kodi source selection followed by explicit, read-only subfolder navigation."""
import ntpath
import os
import re
from urllib.parse import unquote, urlsplit

from paths import display_path

_BRACKETS = str.maketrans({"[": "［", "]": "］"})


def _plain(value):
    # A filename must not become a Kodi colour tag or terminal/control sequence.
    return "".join(c for c in value if c.isprintable()).translate(_BRACKETS)


def _child_name(parent, child):
    """Accept only immediate directory children from the listing adapter."""
    if not isinstance(child, str):
        return None
    if "://" in parent:
        try:
            p, c = urlsplit(parent), urlsplit(child)
        except ValueError:
            return None
        prefix = p.path.rstrip("/") + "/"
        if (p.scheme, p.netloc) != (c.scheme, c.netloc) or not c.path.startswith(prefix):
            return None
        name = unquote(c.path[len(prefix):].rstrip("/"))
        if "/" in name or "\\" in name or c.query or c.fragment:
            return None
    else:
        # Preserve drive letters, UNC roots and original path bytes. In particular,
        # splitting a Windows path with POSIX rules loses the intended folder name.
        path = ntpath if re.match(r"^(?:[A-Za-z]:|\\\\)", parent) else os.path
        trimmed = path.normpath(child)
        separators = "/\\" if path is ntpath else "/"
        def comparable(value):
            return path.normcase(path.normpath(value)).rstrip(separators)
        # ntpath.dirname adds a separator at a UNC share root, even if
        # Kodi returned the starting location without one.
        parent_dir = comparable(parent)
        if comparable(path.dirname(trimmed)) != parent_dir or comparable(trimmed) == parent_dir:
            return None
        name = path.basename(trimmed)
    if name in ("", ".", ".."):
        return None
    return _plain(name)


def pick_folder(dialog, io, heading, *, scan_label="Scan this folder",
                up_label="Up one level", unavailable_label="Could not browse this folder.",
                sources="video", root=None, browse_sources_label=None, browse_drives_label=None):
    """Return the explicitly confirmed path, or None on Back/cancel at the root.

    Native Kodi supplies the starting location (and handles its credentials).
    This layer does not examine files, add sources, resolve mount credentials, or
    normalize the actual path sent to the scanner.
    """
    if root is None:
        if browse_sources_label and browse_drives_label:
            source_kind = dialog.select(heading, [browse_sources_label, browse_drives_label])
            if source_kind not in (0, 1):
                return None
            if source_kind == 1:
                sources = ""  # Kodi native picker: local drives and network shares.
        root = dialog.browseSingle(0, heading, sources)
    if not root:
        return None

    stack = [(root, None)]  # path and last focused child
    while stack:
        folder, restore = stack[-1]
        label = f"{heading}: {_plain(display_path(folder))}"
        try:
            directories, _ = io.listdir(folder)
        except (OSError, RuntimeError, ValueError):
            dialog.ok(label, unavailable_label)
            stack.pop()
            continue

        children = {}
        for path in directories:
            name = _child_name(folder, path)
            if name:
                children.setdefault(path, name)
        ordered = sorted(children, key=lambda path: (children[path].casefold(), children[path], path))
        actions = [scan_label] + ([up_label] if len(stack) > 1 else [])
        offset = len(actions)
        # A fresh visit with folders highlights the first folder, not a potentially
        # broad scan. Leaf folders start on Scan this folder.
        focus = offset if ordered else 0
        if restore in children:
            focus = offset + ordered.index(restore)

        selected = dialog.select(label, actions + ["› " + children[path] for path in ordered], preselect=focus)
        if selected < 0 or (selected == 1 and len(stack) > 1):
            stack.pop()
            continue
        if selected == 0:
            return folder
        if selected >= len(ordered) + offset:
            return None
        child = ordered[selected - offset]
        stack[-1] = (folder, child)
        stack.append((child, None))
    return None
