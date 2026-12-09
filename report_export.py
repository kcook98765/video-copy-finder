"""Allowlisted report formatting and exclusive creation of a user-approved file."""
import os
import re
from collections import Counter
from uuid import uuid4

MATCHES = {
    "same_path": "Multiple Kodi entries refer to the same path.",
    "same_title_id": "Different paths share a Kodi movie provider ID.",
    "title_year_hint": "Kodi titles and years match; not proof of identical content.",
    "exact": "Equal-size files have identical SHA-256 results.",
    "filename_year": "Normalized filenames and year match; no content comparison.",
    "filename_no_year": "Normalized filenames match, but a year is missing; weak hint.",
}
WARNINGS = {
    "entry_limit": "Entry limit reached",
    "depth_limit": "Folder depth limit reached",
    "unavailable_folder": "Unavailable or unverified folder",
    "unreadable_file": "Could not inspect file",
    "changed_file": "Changed before verification",
    "changed_or_incomplete": "Changed or incomplete read",
    "read_failed": "Read failed",
}
VERSIONS = re.compile(r"^([0-9]{1,2}\.[0-9]{1,2}(?:\.[0-9]{1,3})?)(?=$|[ +\-])")
SOURCE_NAMES = {"local": "Local", "smb": "SMB", "nfs": "NFS", "other": "Other/unknown"}
STATUSES = {"complete": "Complete", "partial": "Partial", "cancelled": "Cancelled",
            "failed": "Failed"}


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
    source_names = sorted({SOURCE_NAMES.get(s, "Other/unknown") for s in sources if isinstance(s,str)})
    lines = ["Video Copy Finder - redacted test report",
             f"Add-on: {_version(versions[0])} | Kodi: {_version(versions[1])}",
             "Scan: " + ("Quick Scan" if quick else "Full Scan"),
             "Sources: " + (", ".join(source_names) or "Unknown"),
             "Status: " + STATUSES.get(data.get("state"), "Unknown")]
    fields = (("Movies checked","movies"),("Shared-path groups","same_path"),
              ("Movie ID groups","same_title_id"),("Title/year hints","title_year_hint")) if quick else (
              ("Video files found","found"),("Files hashed","hashed"),
              ("Verified groups","exact"),("Possible groups","possible"),("Warnings","warning_count"))
    lines.extend(f"{label}: {_count(data.get(k)):,}" for label,k in fields)
    if not quick:
        warnings = Counter(w for w in data.get("warning_codes", ()) if isinstance(w, str) and w in WARNINGS)
        lines.extend(f"- {WARNINGS[w]}: {n:,}" for w,n in sorted(warnings.items()))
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
