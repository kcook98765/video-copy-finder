"""Video Copy Finder program entry point."""
import json

import xbmc
import xbmcaddon
import xbmcgui
import xbmcvfs

from full_scan import scan_files
from kodi_io import KodiIO
from matcher import classify
from paths import display_path
from quick_scan import read_movies
from report_export import make_report, save_report, source_type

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
    folder = D.browseSingle(0, tr(32050), "files")
    if not folder:
        return
    if folder.startswith("special://"):
        folder = xbmcvfs.translatePath(folder)
    try:
        name = save_report(folder, report)
    except OSError:
        D.ok(tr(32047), tr(32051))
        return
    D.ok(tr(32047), tr(32052).format(name))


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
    if not any(report.values()):
        action = D.select(tr(32012).format(len(movies)), [tr(32047)])
        if action == 0:
            export_report("quick", export_data, sources)
        return
    while True:
        labels = [f"{tr(n)} ({len(report[key])})" for key,n in categories] + [tr(32047)]
        mode = D.select(tr(32013).format(len(movies)), labels)
        if mode < 0:
            return
        if mode == len(categories):
            export_report("quick", export_data, sources)
            continue
        key, n = categories[mode]
        groups = report[key]
        if not groups:
            continue
        while True:
            group = D.select(tr(n), [tr(32014).format(plain(index[ids[0]]["title"]), len(ids))
                                     for ids in groups])
            if group < 0:
                break
            ids = groups[group]
            show_match(tr(n), "\n\n".join(movie_detail(index[i]) for i in ids),
                       "quick", export_data, sources, key, len(ids))


def full():
    roots = []
    while True:
        source = D.browseSingle(0, tr(32017), "video")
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
    summary = tr(32026).format(label, result["found"], result["hashed"],
                              len(result["groups"]), result["warning_count"])
    options = [tr(32027)]
    groups = result["groups"]
    options += [tr(32030).format(plain(g["paths"][0]), len(g["paths"]),
                                  g["size"]) for g in groups]
    reasons = {"entry_limit":32032,"depth_limit":32033,"unavailable_folder":32034,
               "unreadable_file":32035,"changed_file":32036,"changed_or_incomplete":32037,"read_failed":32038}
    possible = result["possible"]
    options.append(tr(32039).format(len(possible)))
    options.append(tr(32047))
    sources = {source_type(root) for root in roots}
    export_data = {k: result[k] for k in ("state", "found", "hashed", "warning_count")}
    export_data.update(exact=len(groups), possible=len(possible),
                       warning_codes=[reason for _,reason in result["warnings"]])
    while True:
        i = D.select(summary, options)
        if i < 0:
            return
        if not i:
            warnings = "\n".join(f"{plain(path)}: {tr(reasons[reason])}" for path,reason in result["warnings"])
            if result["warning_count"] > len(result["warnings"]):
                warnings += "\n" + tr(32031)
            D.textviewer(tr(32027), summary + "\n\n" + warnings, usemono=False)
        elif i == len(groups) + 1:
            possible_report(possible, export_data, sources)
        elif i == len(groups) + 2:
            export_report("full", export_data, sources)
        else:
            g = groups[i-1]
            details = f'SHA-256: {g["sha256"]}\n\n' + "\n".join(plain(path) for path in g["paths"])
            show_match(tr(32003), details, "full", export_data, sources, "exact", len(g["paths"]))


def possible_report(groups, export_data, sources):
    if not groups:
        D.ok(tr(32040), tr(32044))
        return
    def item(g):
        year = str(g["year"]) if g["year"] else tr(32045)
        return tr(32041).format(plain(g["title"]), year, len(g["files"]))
    while True:
        selected = D.select(tr(32040), [item(g) for g in groups])
        if selected < 0:
            return
        g = groups[selected]
        reason = tr(32042 if g["year"] else 32043)
        details = "\n".join(
            tr(32046).format(plain(path), size) for path, size in g["files"])
        show_match(tr(32040), reason + "\n\n" + details, "full", export_data, sources,
                   "filename_year" if g["year"] else "filename_no_year", len(g["files"]))


def main():
    while True:
        i = D.select(tr(32000), [tr(32001), tr(32002)])
        if i < 0:
            return
        [quick, full][i]()


if __name__ == "__main__":
    main()
