"""Video Copy Finder program entry point."""
import json
import ntpath
from urllib.parse import unquote

import xbmc
import xbmcaddon
import xbmcgui
import xbmcvfs

from folder_picker import pick_folder
from full_scan import scan_files
from kodi_io import KodiIO
from matcher import classify
from paths import display_path
from quick_scan import read_movies
from report_export import (make_private_report, make_report, save_private_report,
                           save_report, source_type)
from results_ui import LIST, PAGE_SIZE, select as select_results

ADDON = xbmcaddon.Addon()
D = xbmcgui.Dialog()


def tr(n):
    return ADDON.getLocalizedString(n)


def plain(value):
    return " ".join(str(value).split()).translate(str.maketrans({"[": "［", "]": "］"}))


def rpc(method, params):
    if method != "VideoLibrary.GetMovies":
        raise RuntimeError("unsupported operation")
    r = json.loads(xbmc.executeJSONRPC(json.dumps(
        {"jsonrpc": "2.0", "id": 1, "method": method, "params": params})))
    if "error" in r or not isinstance(r.get("result"), dict):
        raise RuntimeError("library query failed")
    return r["result"]


def movie_detail(m):
    streams = m.get("streamdetails") or {}
    video = streams.get("video") or []
    v = video[0] if video and isinstance(video[0], dict) else {}
    pixels = f'{v.get("width")} × {v.get("height")}' if v.get("width") and v.get("height") else tr(32008)
    mins = str(m.get("runtime") // 60) if isinstance(m.get("runtime"), int) and m["runtime"] else tr(32008)
    state = (tr(32028) if m.get("playcount") else tr(32029)) if isinstance(m.get("playcount"), int) else tr(32008)
    return tr(32016).format(plain(m.get("title") or tr(32008)),
                            plain(m.get("year") or tr(32008)), pixels, mins, state,
                            plain(display_path(m.get("display_path", m.get("path")))))


def export_report(mode, data, sources, match=None, entries=0):
    report = make_report(mode, data, sources=sources,
                         versions=(ADDON.getAddonInfo("version"), xbmc.getInfoLabel("System.BuildVersion")),
                         match=match, entries=entries)
    D.textviewer(tr(32048), report, usemono=False)
    if not D.yesno(tr(32047), tr(32049)):
        return
    save_export(tr(32047), report, save_report)


def save_export(title, report, writer):
    folder = D.browseSingle(0, tr(32050), "files")
    if not folder:
        return
    if folder.startswith("special://"):
        folder = xbmcvfs.translatePath(folder)
    try:
        name = writer(folder, report)
    except (OSError, ValueError):
        D.ok(title, tr(32051))
        return
    D.ok(title, tr(32052).format(name))


def export_private(mode, result, *, roots=(), movies=()):
    if not D.yesno(tr(32055), tr(32056)):
        return
    report = make_private_report(
        mode, result, roots=roots, movies=movies,
        versions=(ADDON.getAddonInfo("version"), xbmc.getInfoLabel("System.BuildVersion")))
    save_export(tr(32055), report, save_private_report)


def browse_report(title, summary, count, item, choose, redacted, private):
    """Keep the same page, row and action column when returning from dialogs."""
    page = row = 0
    focus = LIST
    last = max(0, (count-1)//PAGE_SIZE)
    actions = ((tr(32047), "redacted"), (tr(32055), "private"), (tr(32059), "back"))
    while True:
        start = page * PAGE_SIZE
        entries = [("entry", i, *item(i)) for i in range(start, min(start+PAGE_SIZE, count))]
        if not entries:
            entries = [("empty", 0, tr(32060), tr(32061))]
        if page:
            entries.insert(0, ("previous", 0, tr(32057), tr(32062)))
        if page < last:
            entries.append(("next", 0, tr(32058), tr(32062)))
        subtitle = summary if not last else f"{summary}  ·  {tr(32063).format(page+1, last+1)}"
        answer = select_results(ADDON.getAddonInfo("path"), title, subtitle,
                                [(label, details) for _, _, label, details in entries],
                                actions, selected=row, focus=focus)
        if answer is None:
            return
        action, row, focus = answer
        if action == "back":
            return
        if action == "redacted":
            redacted()
        elif action == "private":
            private()
        else:
            kind, value, _, _ = entries[row]
            if kind == "entry":
                choose(value)
            elif kind == "next":
                page, row = page+1, 1  # Skip the previous-page row.
            elif kind == "previous":
                page, row = page-1, PAGE_SIZE-1+int(page-1>0)


def short_file(path):
    safe = display_path(path)
    # Short label in the list; the right pane and details retain host/folder.
    return plain(unquote(ntpath.basename(safe)) or safe)


def show_match(title, details, mode, data, sources, match, entries):
    while True:
        action = D.select(title, [tr(32053), tr(32054)])
        if action < 0:
            return
        if action == 0:
            D.textviewer(title, details, usemono=False)
        else:
            export_report(mode, data, sources, match, entries)


def quick():
    progress = xbmcgui.DialogProgress()
    progress.create(tr(32001), tr(32005))
    try:
        movies = read_movies(rpc, cancelled=progress.iscanceled)
        report = classify(movies)
    except InterruptedError:
        progress.close()
        progress = None
        D.ok(tr(32001), tr(32006))
        return
    except (RuntimeError, ValueError, TypeError):
        progress.close()
        progress = None
        D.ok(tr(32001), tr(32007))
        return
    finally:
        if progress is not None:
            progress.close()
    index = {m["id"]: m for m in movies}
    categories = [("same_path", 32009), ("same_title_id", 32010), ("title_year_hint", 32011)]
    sources = {m.get("source_type", "other") for m in movies}
    export_data = {"state": "complete", "movies": len(movies),
                   **{key: len(report[key]) for key,n in categories}}
    def redacted():
        export_report("quick", export_data, sources)

    def private():
        export_private("quick", report, movies=movies)

    notes = {32009:32064, 32010:32065, 32011:32066}

    def choose(category):
        key, number = categories[category]
        groups = report[key]
        def item(i):
            ids = groups[i]
            return tr(32014).format(plain(index[ids[0]]["title"]), len(ids)), tr(notes[number])
        def group(i):
            ids = groups[i]
            show_match(tr(number), "\n\n".join(movie_detail(index[j]) for j in ids),
                       "quick", export_data, sources, key, len(ids))
        browse_report(tr(number), tr(32072).format(len(groups)), len(groups),
                      item, group, redacted, private)

    browse_report(tr(32001), tr(32013).format(len(movies)), len(categories),
                  lambda i: (f"{tr(categories[i][1])} ({len(report[categories[i][0]])})",
                             tr(notes[categories[i][1]])), choose, redacted, private)


def full():
    roots = []
    while True:
        source = pick_folder(D, KodiIO(), tr(32017), scan_label=tr(32073),
                             up_label=tr(32074), unavailable_label=tr(32075),
                             browse_sources_label=tr(32076), browse_drives_label=tr(32077))
        if not source:
            break
        if source not in roots:
            roots.append(source)
        if not D.yesno(tr(32002), tr(32018)):
            break
    if not roots:
        return
    if not D.yesno(tr(32002), tr(32019).format("\n".join(plain(display_path(p)) for p in roots))):
        return

    progress = xbmcgui.DialogProgress()
    progress.create(tr(32002), tr(32020))
    def update(stage, n, total):
        if stage == "inventory":
            progress.update(0, tr(32021).format(n))
        else:
            progress.update(min(99, int(100*n/max(total,1))), tr(32022).format(n,total))
    try:
        result = scan_files(roots, KodiIO(), progress.iscanceled, update)
    finally:
        progress.close()
    label = tr({"complete": 32023, "partial": 32024, "cancelled": 32025}[result["state"]])
    groups, possible = result["groups"], result["possible"]
    summary = tr(32026).format(label, result["found"], result["hashed"],
                              len(groups), result["warning_count"])
    reasons = {"entry_limit":32032,"depth_limit":32033,"unavailable_folder":32034,
               "unreadable_file":32035,"changed_file":32036,"changed_or_incomplete":32037,"read_failed":32038}
    sources = {source_type(root) for root in roots}
    export_data = {k: result[k] for k in ("state", "found", "hashed", "warning_count")}
    export_data.update(exact=len(groups), possible=len(possible),
                       warning_codes=[reason for _,reason in result["warnings"]])

    def redacted():
        export_report("full", export_data, sources)

    def private():
        export_private("full", result, roots=roots)

    def exact_list():
        def item(i):
            g = groups[i]
            return (tr(32030).format(short_file(g["paths"][0]), len(g["paths"]), g["size"]),
                    tr(32067) + "\n\n" + plain(g["paths"][0]))
        def detail(i):
            g = groups[i]
            details = f'SHA-256: {g["sha256"]}\n\n' + "\n".join(plain(path) for path in g["paths"])
            show_match(tr(32003), details, "full", export_data, sources, "exact", len(g["paths"]))
        browse_report(tr(32003), tr(32072).format(len(groups)), len(groups),
                      item, detail, redacted, private)

    def possible_list():
        def item(i):
            g = possible[i]
            year = str(g["year"]) if g["year"] else tr(32045)
            return tr(32041).format(plain(g["title"]), year, len(g["files"])), tr(32042 if g["year"] else 32043)
        def detail(i):
            g = possible[i]
            details = "\n".join(tr(32046).format(plain(path), size) for path, size in g["files"])
            show_match(tr(32040), item(i)[1] + "\n\n" + details, "full", export_data, sources,
                       "filename_year" if g["year"] else "filename_no_year", len(g["files"]))
        browse_report(tr(32040), tr(32072).format(len(possible)), len(possible),
                      item, detail, redacted, private)

    def warnings_list():
        warnings = "\n".join(f"{plain(path)}: {tr(reasons[reason])}" for path,reason in result["warnings"])
        if result["warning_count"] > len(result["warnings"]):
            warnings += "\n" + tr(32031)
        D.textviewer(tr(32027), summary + "\n\n" + (warnings or tr(32071)), usemono=False)

    options = (
        (tr(32068).format(len(groups)), tr(32067)),
        (tr(32039).format(len(possible)), tr(32069)),
        (tr(32027), tr(32070)),
    )
    browse_report(tr(32002), summary, len(options), options.__getitem__,
                  lambda i: (exact_list, possible_list, warnings_list)[i](), redacted, private)


def main():
    while True:
        i = D.select(tr(32000), [tr(32001), tr(32002)])
        if i < 0:
            return
        [quick, full][i]()


if __name__ == "__main__":
    main()
