"""Allowlisted report formatting and exclusive creation of a user-approved file."""
import json
import os
import re
from collections import Counter
from uuid import uuid4

from folder_inspection import ART_ROLES
from paths import report_path as private_path

MATCHES = {
    "same_path": "Multiple Kodi entries refer to the same path.",
    "same_title_id": "Different paths share a Kodi movie provider ID.",
    "title_year_hint": "Kodi titles and years match. This is metadata evidence only.",
    "exact": "Equal-size files have identical SHA-256 results.",
    "filename_year": "Normalized filenames and year match; no content comparison.",
    "filename_no_year": "Normalized filenames match, but a year is missing; weak hint.",
}
WARNINGS = {
    "entry_limit": "Entry limit reached",
    "depth_limit": "Folder depth limit reached",
    "unavailable_folder": "Folder unavailable",
    "unverified_folder": "Folder listing unverified",
    "unreadable_file": "Could not inspect file",
    "changed_file": "File changed during scan",
    "unverified_read": "File byte count unverified",
    "read_failed": "Read failed",
}
HEALTH_WARNINGS = {
    "limit": "Entry budget reached",
    "depth": "Folder depth limit reached",
    "unavailable": "Folder or entry unavailable",
    "unsafe": "Unsafe or nonregular entry",
    "unsupported": "Unsupported folder source",
    "changed": "Folder changed during inspection",
    "empty_network": "Empty VFS response could not be verified",
    "ambiguous": "Directory listing contained ambiguous names",
    "visibility": "Visibility of hidden entries unverified",
    "windows_ancestor_limit": "Windows parent folder verification limit reached",
    "windows_name": "Windows name missing, changed or ambiguous",
    "windows_unsafe": "Windows reparse point, placeholder or unsafe entry",
    "windows_identity": "Windows folder or file identity unverified",
    "windows_metadata": "Windows entry metadata unverified",
    "windows_handle": "Windows metadata handle unavailable",
}
VERSIONS = re.compile(r"^([0-9]{1,2}\.[0-9]{1,2}(?:\.[0-9]{1,3})?)(?=$|[ +\-])")
SOURCE_NAMES = {"local": "Local", "smb": "SMB", "nfs": "NFS", "other": "Other/unknown"}
STATUSES = {"complete": "Complete", "partial": "Partial", "cancelled": "Cancelled",
            "failed": "Failed", "truncated": "Truncated", "unverified": "Unverified"}


def source_type(path):
    if not isinstance(path, str) or not path:
        return "other"
    scheme, sep, _ = path.partition("://")
    if not sep or scheme.casefold() == "special":
        return "local"
    if scheme.casefold() in ("smb", "nfs"):
        return scheme.casefold()
    return "other"


def _count(n):
    return n if type(n) is int and 0 <= n <= 10**15 else 0


def _version(s):
    found = VERSIONS.match(s) if isinstance(s, str) else None
    return found.group(1) if found else "Unknown"


def make_report(mode, data, *, sources=(), versions=("", ""), match=None, entries=0):
    """Build text solely from fixed labels, numeric counts and approved enums."""
    quick = mode == "quick"
    health = mode == "health"
    scan_name = {"quick": "Scan Kodi Movie Library", "full": "Scan Selected Folders",
                 "health": "Folder Health"}[mode]
    source_names = sorted({SOURCE_NAMES.get(s, "Other/unknown") for s in sources if isinstance(s,str)})
    lines = ["Video Copy Finder - redacted test report",
             f"Add-on: {_version(versions[0])} | Kodi: {_version(versions[1])}",
             "Scan: " + scan_name,
             "Sources: " + (", ".join(source_names) or "Unknown"),
             "Status: " + STATUSES.get(data.get("state"), "Unknown")]
    if health:
        scope = "Selected folder and subfolders" if data["recursive"] else "Selected folder only"
        checked, complete, work, budget, depth = data["scan_counts"]
        lines.extend((
            f"Scope: {scope}",
            f"Folders checked: {_count(checked):,}",
            f"Complete folder listings: {_count(complete):,}",
            f"Scan budget: {_count(work):,}/{_count(budget):,}",
            f"Maximum depth: {_count(depth):,}",
            f"Artwork observed: {_count(data['counts'][0]):,}",
            f"Warnings: {_count(data['warning_count']):,}",
        ))
        for role in ART_ROLES:
            label = "Legacy TBN" if role == "legacy_tbn" else role.capitalize()
            lines.append(f"{label}: {_count(data['roles'].get(role)):,}")
        if data["state"] != "complete":
            lines.append("Totals reflect only observed entries. Coverage is incomplete.")
    else:
        fields = (("Movies checked", "movies"), ("Shared-path groups", "same_path"),
                  ("Movie ID groups", "same_title_id"), ("Title/year hints", "title_year_hint")) if quick else (
                  ("Video files found", "found"), ("Files hashed", "hashed"),
                  ("Verified groups", "exact"), ("Possible groups", "possible"), ("Warnings", "warning_count"))
        lines.extend(f"{label}: {_count(data.get(key)):,}" for label, key in fields)
    if not quick:
        labels = HEALTH_WARNINGS if health else WARNINGS
        codes = (code for _, code in data["warnings"]) if health else data.get("warning_codes", ())
        summary = data.get("warning_summary") if health else None
        warnings = ({code: _count(summary[code]) for code in labels if code in summary}
                    if isinstance(summary, dict) else
                    Counter(code for code in codes if isinstance(code, str) and code in labels))
        lines.extend(f"- {labels[code]}: {count:,}" for code, count in sorted(warnings.items()))
        omitted = max(0, _count(data.get("warning_count")) - sum(warnings.values()))
        if omitted:
            lines.append(f"- Other or not individually listed: {omitted:,}")
    if isinstance(match,str) and match in MATCHES:
        lines += ["", "Selected match: " + MATCHES[match],
                  f"Entries in group: {_count(entries):,}"]
        if match != "same_path":
            lines.append("Files: " + ", ".join("File "+str(i) for i in range(1,min(_count(entries),12)+1))
                         + (" (additional files omitted)" if _count(entries)>12 else ""))
    lines += ["", "No filenames, paths, titles, identifiers, or hashes were included.",
              "Add anonymized examples separately if they help explain your result."]
    return "\n".join(lines)+"\n"


def save_report(folder, report):
    """Only ordinary filesystem paths, including OS-mounted shares. Never truncate."""
    if (not isinstance(folder,str) or "://" in folder or not os.path.isabs(folder)
            or not os.path.isdir(folder)):
        raise OSError("select a writable filesystem folder")
    name = "video-copy-finder-report-" + uuid4().hex[:12] + ".txt"
    path = os.path.join(folder, name)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="ascii", newline="\n") as f:
        f.write(report)
    return name


_QUICK_KINDS = ("same_path", "same_title_id", "title_year_hint")
_PRIVATE_NOTICE = "Private report: contains names and paths. Do not share it publicly."


def _known_int(value):
    return value if type(value) is int and value >= 0 else None


def _report_group(kind, entries, **details):
    return {"kind": kind, "evidence": MATCHES[kind], "entries": entries, **details}


def _movie_entry(movie):
    # The matcher's internal path key is a digest, not a filesystem path.
    # The display path has already been stripped of credentials.
    out = {"path": private_path(movie.get("display_path"))}
    if isinstance(movie.get("title"), str):
        out["title"] = movie["title"]
    for saved, source in (("year", "year"), ("runtime_seconds", "runtime"), ("playcount", "playcount")):
        value = _known_int(movie.get(source))
        if value is not None and (saved != "year" or value > 0):
            out[saved] = value
    streams = movie.get("streamdetails")
    video = streams.get("video") if isinstance(streams, dict) else None
    first = video[0] if isinstance(video, list) and video else None
    if isinstance(first, dict):
        width, height = (_known_int(first.get(key)) for key in ("width", "height"))
        if width and height:
            out["width"], out["height"] = width, height
    return out


def make_private_report(mode, data, *, roots=(), movies=(), versions=("", "")):
    """Serialize all retained groups (not a whole filesystem inventory).

    For a folder scan, pass the scan result and selected roots. For a library
    scan, pass the classified match groups and the Kodi movie records.
    """
    output = {
        "report": "Video Copy Finder - private local report",
        "schema_version": 1,
        "notice": _PRIVATE_NOTICE,
        "addon_version": _version(versions[0]),
        "kodi_version": _version(versions[1]),
    }
    groups = []
    if mode == "quick":
        movie_index = {m["id"]: m for m in movies}
        for kind in _QUICK_KINDS:
            for ids in data[kind]:
                groups.append(_report_group(kind, [_movie_entry(movie_index[i]) for i in ids]))
        output.update(scan="Scan Kodi Movie Library", status="Complete",
                      summary={"movies_checked": len(movie_index),
                               **{kind: len(data[kind]) for kind in _QUICK_KINDS}},
                      notes=["Library matches are metadata clues, not proof of identical files.",
                             "The library scan does not read file sizes or media contents."])
    elif mode == "full":
        for group in data["groups"]:
            groups.append(_report_group("exact", [
                {"path": private_path(path), "size_bytes": group["size"]} for path in group["paths"]
            ]))
        for group in data["possible"]:
            kind = "filename_year" if group["year"] is not None else "filename_no_year"
            groups.append(_report_group(kind, [
                {"path": private_path(path), "size_bytes": size} for path, size in group["files"]
            ], title=group["title"], year=group["year"]))
        warnings = [{"path": private_path(path), "code": code,
                     "reason": WARNINGS.get(code, "Other warning")} for path, code in data["warnings"]]
        output.update(scan="Scan Selected Folders", status=STATUSES.get(data["state"], "Unknown"),
                      roots=[private_path(path) for path in roots],
                      summary={"video_files_found": data["found"], "files_hashed": data["hashed"],
                               "bytes_read_for_hashing": data["read_bytes"], "verified_groups": len(data["groups"]),
                               "possible_groups": len(data["possible"]), "warnings": data["warning_count"]},
                      warnings=warnings, warnings_not_retained=max(0, data["warning_count"] - len(warnings)),
                      notes=["Possible matches use filenames, not a content comparison or quality judgment.",
                             "A partial or cancelled scan may not include all files.",
                             "ISO images are checked as whole files; files inside them are not inspected."])
    else:
        raise ValueError("unknown scan mode")
    output["groups"] = groups
    return json.dumps(output, ensure_ascii=False, indent=2) + "\n"


def save_private_report(folder, report):
    """Write a new UTF-8 JSON report; never overwrite a path or a media file."""
    if (not isinstance(folder, str) or "://" in folder or not os.path.isabs(folder)
            or not os.path.isdir(folder)):
        raise OSError("select a writable filesystem folder")
    # JSON escapes unusual filesystem surrogates without changing the decoded
    # value. Encode before opening to avoid leaving a file after encoding errors.
    data = report.encode("utf-8", "backslashreplace")
    name = "video-copy-finder-private-" + uuid4().hex[:12] + ".json"
    fd = os.open(os.path.join(folder, name),
                 os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0), 0o600)
    with os.fdopen(fd, "wb") as f:
        if f.write(data) != len(data):
            raise OSError("incomplete report write")
    return name
