"""Read-only observations, an immutable dry-run plan and two text renderers."""
from dataclasses import dataclass, field
from pathlib import PurePosixPath
from urllib.parse import unquote

from folder_inspection import (PREVIEW_LIMIT, InspectionError, candidate_folder,
                               find_entry, folder_path, holding_preview, stable_folder)
from full_scan import VIDEO
from paths import display_path, plain

DRY_RUN = "dry-run"
OPERATIONS = {"delete": (32236, "delete_mode"), "move": (32237, "move_mode")}
_RESERVED = {"bin", "boot", "dev", "etc", "lib", "lib64", "proc", "run", "sbin", "sys", "usr",
             "windows", "program files", "program files (x86)", "programdata", "system volume information",
             "$recycle.bin"}
_HOLDING_BLOCKERS = {"unmapped": 32258, "overlap": 32157, "conflict": 32160,
                     "windows_alias": 32198, "ambiguous": 32140}


@dataclass(frozen=True)
class DryRunPlan:
    operation: str
    source: str = ""
    destination: str = ""
    matched_bytes: bool = False
    identity_matched: bool = False
    setting_ignored: bool = False
    blockers: tuple = ()
    exact_paths: tuple = field(default=(), repr=False)
    mode: str = field(default=DRY_RUN, init=False)


def ignored_setting(operation, read_setting):
    """There is only one mode, even when the settings provider fails."""
    try:
        value = read_setting(OPERATIONS[operation][1])
    except (AttributeError, KeyError, OSError, RuntimeError, TypeError, ValueError):
        return True
    return value is not None and (type(value) is not str or value not in ("", DRY_RUN))


def _shown(raw):
    # Malformed inputs are withheld rather than repaired for display.
    if not isinstance(raw, str) or len(raw) > 8192 or not all(c.isprintable() for c in raw):
        return ""
    safe = display_path(raw)
    decoded = unquote(safe)
    if unquote(decoded) != decoded or not all(c.isprintable() for c in decoded):
        return ""
    if ("://" in decoded and ("://" not in safe or decoded.count("://") > 1
                            or not safe.lower().startswith(("smb://", "nfs://", "http://", "https://")))):
        return ""
    if "://" in decoded:
        url_path = decoded.split("://", 1)[1].partition("/")[2]
        if "?" in url_path or "#" in url_path or ("@" in url_path and ":" in url_path):
            return ""
    if decoded.startswith(("//", "\\\\")) and set(decoded.replace("\\", "/").split("/")[2]) & set("@:"):
        return ""
    if "|" in decoded:
        return ""
    return plain(safe)


def _path(raw):
    try:
        return folder_path(raw)
    except InspectionError:
        return None


def _reserved(path):
    parts = tuple(part.casefold() for part in path.parts)
    return bool(parts and parts[0] in _RESERVED) or ".kodi" in parts


def _single_video(raw, path):
    return (path is not None and bool(path.parts) and (not path.remote or len(path.parts) >= 2)
            and not raw.endswith("/") and (not path.windows or not raw.endswith("\\"))
            and PurePosixPath(path.parts[-1]).suffix.lower() in VIDEO)


def _direct_path(path):
    # Exact examples only for an ordinary POSIX file. Leave alternate path syntax,
    # credential setup and VFS backends outside the direct-rename proposal.
    decoded = unquote(path.path)
    return (path.namespace == ("local",) and bool(_shown(path.path))
            and not any(c in decoded for c in "?#|:\\"))


def _posix_signature(sig, count):
    return (isinstance(sig, tuple) and len(sig) == count and all(type(n) is int for n in sig)
            and sig[0] > 0 and sig[3] > 0 and sig[4] > 0)


def _destination(dest, entry, io, check, reasons):
    if dest is None or not _direct_path(dest) or _reserved(dest):
        reasons.append(32252)
        return
    parent = stable_folder(dest.parent(), io, PREVIEW_LIMIT, check)
    dir_sig = parent.stamp[1] if len(parent.stamp) == 2 else ()
    if parent.state != "complete":
        reasons.append(32259)
    elif any(item.name.casefold() == dest.parts[-1].casefold() for item in parent.entries):
        reasons.append(32160)
    elif not entry or not _posix_signature(entry.signature, 6) or not _posix_signature(dir_sig, 6):
        reasons.append(32259)
    elif entry.signature[3] != dir_sig[3]:
        reasons.append(32260)


def plan_dry_run(operation, raw, io, *, matched_bytes=False, scan_complete=False, scan_signature=None,
                 shared=False, reference=None, mappings=(), media_roots=(), setting_ignored=False,
                 video_sources=lambda: (), check=lambda: None):
    """Build a plan from bounded read-only checks. There is no execution step."""
    if operation not in OPERATIONS:
        raise ValueError("Unsupported dry-run action")
    check()
    reasons = []
    if not scan_complete:
        reasons.append(32253)
    if not matched_bytes:
        reasons.append(32254)
    if shared:
        reasons.append(32255)

    source = _path(raw)
    shown = _shown(raw)
    if not shown or not _single_video(raw, source) or _reserved(source):
        return DryRunPlan(operation, shown, matched_bytes=matched_bytes, setting_ignored=setting_ignored,
                          blockers=tuple(reasons + [32252]))

    retained = _path(reference)
    entry = None
    before = candidate_folder(source, io, check)
    if before.state == "complete":
        entry = find_entry(before, source.parent(), source.parts[-1])
    else:
        reasons.append(32256)

    same_identity = False
    if not _direct_path(source) or not entry or not _posix_signature(entry.signature, 6):
        reasons.append(32257)
    elif matched_bytes:
        if not _posix_signature(scan_signature, 5):
            reasons.append(32257)
        elif entry.signature[:5] == scan_signature:
            same_identity = True
            if any(other is not entry and other.signature[3:5] == entry.signature[3:5]
                   for other in before.entries):
                reasons.append(32255)
        else:
            reasons.append(32162)

    if reference is not None:
        if retained is not None and source.relative_to(retained) == ():
            reasons.append(32261)
        elif not _single_video(reference, retained) or not _direct_path(retained) or _reserved(retained):
            reasons.append(32262)
        else:
            retained_snapshot = candidate_folder(retained, io, check)
            retained_entry = find_entry(retained_snapshot, retained.parent(), retained.parts[-1])
            if (retained_snapshot.state != "complete" or not retained_entry
                    or not _posix_signature(retained_entry.signature, 6)):
                reasons.append(32262)
            elif entry and entry.signature[3:5] == retained_entry.signature[3:5]:
                reasons.append(32261)

    dest = None
    if operation == "move" and before.state == "complete":
        roots = tuple(media_roots) + tuple(video_sources()) + ((retained.parent().path,) if retained else ())
        status, dest = holding_preview(source, mappings, roots, io, check)
        if status == "not_listed":
            _destination(dest, entry, io, check, reasons)
        else:
            reasons.append(_HOLDING_BLOCKERS.get(status, 32158))
    if before.state == "complete" and (reference is not None or operation == "move"):
        if candidate_folder(source, io, check) != before:
            same_identity = False
            reasons.append(32162)

    blockers = tuple(dict.fromkeys(reasons))
    exact = () if blockers else (source.path, dest.path) if dest else (source.path,)
    return DryRunPlan(operation, shown, _shown(dest.path) if dest else "", matched_bytes,
                      same_identity, setting_ignored, blockers, exact)


def render_summary(plan, tr):
    lines = [tr(32263).format(plan.source or tr(32151))]
    if plan.operation == "move":
        lines.append(tr(32264).format(plan.destination or tr(32151)))
    lines += ["", tr(32238 if plan.blockers else 32239),
              tr(32265 if plan.matched_bytes else 32254), tr(32266 if plan.identity_matched else 32257)]
    if plan.setting_ignored:
        lines.append(tr(32267))
    lines += [f"• {tr(code)}" for code in plan.blockers if code not in (32254, 32257)]
    lines += ["", tr(32241)]
    return "\n".join(lines)


def render_developer(plan, tr):
    """Return inert, commented Python source. Nothing here imports Kodi or performs a write."""
    lines = [tr(32242), "", tr(32243 if plan.operation == "move" else 32244)]
    paths = [_path(raw) for raw in plan.exact_paths]
    count = 2 if plan.operation == "move" else 1
    if (plan.blockers or plan.operation not in OPERATIONS or len(paths) != count
            or any(path is None or not _direct_path(path) or _reserved(path) for path in paths)):
        return "\n".join(lines + ["", tr(32245), "", render_summary(plan, tr)])
    # Escape Kodi markup delimiters inside the string literal without changing its Python value.
    args = ", ".join(ascii(path).replace("[", r"\x5b").replace("]", r"\x5d") for path in plan.exact_paths)
    api = "rename" if plan.operation == "move" else "delete"
    return "\n".join(lines + ["", "# import xbmcvfs", f"# success = xbmcvfs.{api}({args})"])
