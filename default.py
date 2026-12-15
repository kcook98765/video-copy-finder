"""Video Copy Finder program entry point."""
from collections import Counter
from dataclasses import replace
import json
import ntpath
from urllib.parse import unquote

import xbmc
import xbmcaddon
import xbmcgui
import xbmcvfs

from file_views import (ABSENT, AVAILABLE, NONFILE, UNVERIFIED, cached_artwork_path,
                        compare_artwork, file_path, file_status, make_file_view, shorten)
from folder_picker import pick_folder
from full_scan import scan_files
from kodi_io import KodiIO, compare_file_size
from matcher import classify
from paths import display_path, plain
from quick_scan import artwork_for_path, read_movies
from report_export import (make_private_report, make_report, save_private_report,
                           save_report, source_type)
from results_ui import LIST, PAGE_SIZE, select as select_results
from review_ui import ReadOnlyReview, shown

ADDON = xbmcaddon.Addon()
D = xbmcgui.Dialog()


def tr(n):
    return ADDON.getLocalizedString(n)


def rpc(method, params):
    if method not in ("VideoLibrary.GetMovies", "Files.GetSources", "Settings.GetSettingValue", "Textures.GetTextures"):
        raise RuntimeError("unsupported operation")
    r = json.loads(xbmc.executeJSONRPC(json.dumps(
        {"jsonrpc": "2.0", "id": 1, "method": method, "params": params})))
    if "error" in r or not isinstance(r.get("result"), dict):
        raise RuntimeError("library query failed")
    return r["result"]


def video_sources():
    try:
        result = rpc("Files.GetSources", {"media": "video", "limits": {"start": 0, "end": 256}})
        limits = result.get("limits")
        sources = result.get("sources")
        if isinstance(limits, dict) and limits == {"start": 0, "end": 0, "total": 0} and not sources:
            return ()
        if isinstance(limits, dict) and isinstance(sources, list):
            roots = tuple(source.get("file") if isinstance(source, dict) else None for source in sources[:256])
            return roots if limits == {"start": 0, "end": len(roots), "total": len(roots)} else (*roots, None)
    except (RuntimeError, ValueError, TypeError):
        pass
    return (None,)  # An unverified source list must not be treated as empty.


def shows_hidden_files():
    try:
        return rpc("Settings.GetSettingValue", {"setting": "filelists.showhidden"}).get("value") is True
    except (RuntimeError, ValueError, TypeError):
        return False


def video_stream(movie):
    streams = movie.get("streamdetails")
    video = streams.get("video") if isinstance(streams, dict) else None
    return video[0] if isinstance(video, list) and video and isinstance(video[0], dict) else {}


def resolution(movie):
    video = video_stream(movie)
    width, height = video.get("width"), video.get("height")
    if type(width) is int and type(height) is int and width > 0 and height > 0:
        return width, height
    return None


def watched_status(movie):
    count = movie.get("playcount")
    if type(count) is not int or count < 0:
        return tr(32008)
    return tr(32028 if count else 32029)


def movie_detail(m, *, include_path=True):
    v = video_stream(m)
    pixels = f'{v.get("width")} × {v.get("height")}' if v.get("width") and v.get("height") else tr(32008)
    mins = str(m.get("runtime") // 60) if isinstance(m.get("runtime"), int) and m["runtime"] else tr(32008)
    codec = plain(v.get("codec") or tr(32008))
    state = watched_status(m)
    info = tr(32016).format(plain(m.get("title") or tr(32008)),
                           plain(m.get("year") or tr(32008)), pixels, codec, mins, state)
    path = shown(m.get("display_path", m.get("path")))
    return info + "\n" + path if include_path and path else info


def movie_file(movie, raw):
    unknown = tr(32008)
    dimensions = resolution(movie)
    codec = video_stream(movie).get("codec")
    seconds = movie.get("runtime")
    fields = ((32218, unknown),
              (32219, "{} × {}".format(*dimensions) if dimensions else unknown),
              (32220, shorten(plain(codec), 28) if isinstance(codec, str) and codec.strip() else unknown),
              (32221, tr(32222).format(*divmod(seconds, 60)) if type(seconds) is int and seconds > 0 else unknown),
              (32275, watched_status(movie)))
    return make_file_view(movie.get("display_path"), raw, movie.get("title", ""), fields, unknown,
                          status=file_status(raw))


def readable_size(size):
    for unit, scale in (("GiB", 2**30), ("MiB", 2**20), ("KiB", 2**10)):
        if size >= scale:
            return tr(32095).format(size / scale, unit, size)
    return tr(32096).format(size)


def compared_movie_file(raw, view):
    status, size, reason, extension = compare_file_size(raw)
    value = readable_size(size) if size is not None else tr(32355).format(
        tr(32008), tr(reason).format(extension or tr(32356)))
    return view.with_size(value, status)


def selected_artwork(raw, refs):
    return compare_artwork(refs, raw, lambda path: xbmcvfs.translatePath(path),
                           lambda ref, url: cached_artwork_path(ref, url, rpc))


def scanned_artwork(raw):
    try:
        refs = artwork_for_path(rpc, raw)
    except (RuntimeError, TypeError, ValueError):
        refs = ()
    return selected_artwork(raw, refs)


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


def browse_report(title, summary, count, item, choose, redacted, private, *, search_text=None, redact_group=None, review=None,
                  search_label=32085, facets=(), initial=0):
    """Keep the same page, row and action column when returning from dialogs."""
    page, row = 0, initial
    focus = LIST
    query = ""
    facet = 0
    visible = list(range(count))
    actions = []
    if search_text:
        actions.append((tr(32203), "filter"))
    if review:
        actions.append((tr(32098), "review"))
    actions.append((tr(32204), "reports"))
    while True:
        last = max(0, (len(visible)-1)//PAGE_SIZE)
        start = page * PAGE_SIZE
        entries = [("entry", i, *item(i)) for i in visible[start:start+PAGE_SIZE]]
        if not entries:
            entries = [("empty", 0, tr(32086) if query or facet else tr(32060), tr(32061))]
        if page:
            entries.insert(0, ("previous", 0, tr(32057), tr(32062)))
        if page < last:
            entries.append(("next", 0, tr(32058), tr(32062)))
        subtitle = tr(32087).format(len(visible), count, plain(query)) if query else summary
        if facet:
            name = tr(facets[facet-1][0])
            subtitle = f"{subtitle} · {name}" if query else tr(32118).format(len(visible), count, name)
        if last:
            subtitle = f"{subtitle}  ·  {tr(32063).format(page+1, last+1)}"
        answer = select_results(ADDON.getAddonInfo("path"), title, subtitle,
                                [(label, details) for _, _, label, details in entries],
                                actions, selected=row, focus=focus)
        if answer is None:
            return
        action, row, focus = answer
        if action == "back":
            return
        if action == "review":
            review()
        elif action == "filter":
            text_label = tr(32115 if search_label == 32116 else 32088)
            choices = [(text_label, "text")]
            if facets:
                choices.append((tr(32114), "resolution"))
            if query or facet:
                choices.append((tr(32089), "clear"))
            option = D.select(tr(search_label), [label for label, _ in choices]) if len(choices) > 1 else 0
            if not 0 <= option < len(choices):
                continue
            choice = choices[option][1]
            if choice == "text":
                term = D.input(text_label, defaultt=query).strip()
                if not term:
                    continue
                query = term
            elif choice == "clear":
                query, facet = "", 0
            elif choice == "resolution":
                selected = D.select(tr(32114), [tr(32117)] + [tr(n) for n, _ in facets], preselect=facet)
                if selected < 0:
                    continue
                facet = selected
            tokens = query.casefold().split()
            predicate = facets[facet-1][1] if facet else None
            visible = [i for i in range(count)
                       if (not predicate or predicate(i))
                       and (not tokens or all(t in search_text(i).casefold() for t in tokens))]
            page, row, focus = 0, 0, LIST
        elif action == "reports":
            kind, value, _, _ = entries[row]
            reports = [(tr(32047), redacted), (tr(32055), private)]
            if redact_group and kind == "entry":
                reports.append((tr(32054), lambda: redact_group(value)))
            choice = D.select(tr(32204), [label for label, _ in reports])
            if 0 <= choice < len(reports):
                reports[choice][1]()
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


def preview_paths(note, paths):
    paths = list(dict.fromkeys(plain(display_path(path)) for path in paths if path))
    if not paths:
        return note
    shown = paths[:2]
    if len(paths) > 2:
        shown.append(tr(32090).format(len(paths) - 2))
    return note + "\n\n" + "\n\n".join(shown)


def show_match(title, details):
    D.textviewer(title, details, usemono=False)


def compare_files(focused, entries, evidence, refresh=None, find_art=None):
    others = [(key, file) for key, file in entries if key != focused[0]]
    if not others:
        D.ok(tr(32216), tr(32225))
        return
    if len(entries) == 2:
        other_key, other = others[0]
    else:
        page, per_page = 0, 50
        while True:
            start = page * per_page
            items = others[start:start + per_page]
            options = []
            for key, file in items:
                parent = shorten(file.parent, 66)
                if key[0] == "movie":
                    location = parent if file.status not in (ABSENT, NONFILE) else tr(file.status)
                    parent = tr(32191).format(key[1], location)
                options.append(xbmcgui.ListItem(label=shorten(file.name, 64), label2=parent))
            if page:
                options.append(xbmcgui.ListItem(label=tr(32057)))
            if start + len(items) < len(others):
                options.append(xbmcgui.ListItem(label=tr(32058)))
            selected = D.select(tr(32227), options, useDetails=True)
            if selected < 0:
                return
            if selected < len(items):
                other_key, other = items[selected]
                break
            page += -1 if page and selected == len(items) else 1
    left, right = focused[1], other
    if refresh:
        left = refresh(focused[0], left)
        right = refresh(other_key, right)
    sides = (tr(32223), tr(32224))
    details = "\n\n".join(f"{side}\n{file.full(tr)}" for side, file in zip(sides, (left, right)))
    try:
        wide = (int(xbmc.getInfoLabel("System.ScreenWidth")) >= 1280
                and int(xbmc.getInfoLabel("System.ScreenHeight")) >= 720)
    except (AttributeError, TypeError, ValueError):
        wide = False
    if not wide:
        show_match(tr(32216), evidence + "\n\n" + details)
        return
    columns = [file.column(side, tr) for side, file in zip(sides, (left, right))]
    artwork = (find_art(focused[0]), find_art(other_key)) if find_art else ()
    statuses = tuple(tr(file.status) if file.status else "" for file in (left, right))
    if artwork:
        statuses = tuple(" · ".join(filter(None, (status, "" if image else tr(32364))))
                         for status, image in zip(statuses, artwork))
    focus = 200
    while True:
        answer = select_results(ADDON.getAddonInfo("path"), tr(32216), tr(32228), (),
                                ((tr(32229), "paths"), (tr(32059), "back")),
                                focus=focus, columns=columns, evidence=evidence,
                                artwork=artwork, statuses=statuses)
        if answer is None or answer[0] == "back":
            return
        _, _, focus = answer
        show_match(tr(32229), details)


def browse_review(title, entries, shortlist, *, evidence="", inspect=None, shortlist_checks, refresh=None, find_art=None):
    """In-memory review, never a queue for writes. None is not an actionable ID."""
    reviewing = entries is None
    page = row = 0
    focus = LIST
    can_compare = not reviewing and len(entries) >= 2
    while True:
        current = list(shortlist.values()) if reviewing else entries
        last = max(0, (len(current)-1)//PAGE_SIZE)
        page = min(last, page)
        start = page * PAGE_SIZE
        rows = [(key, (tr(32100) + " · " if key in shortlist else "") + file.name,
                 file.pane(tr), shorten(file.name, 60), file)
                for key, file in current[start:start+PAGE_SIZE]]
        if not rows:
            rows = [(None, tr(32101), tr(32102), "", None)]
        if page:
            rows.insert(0, ("previous", tr(32057), tr(32062), "", None))
        if page < last:
            rows.append(("next", tr(32058), tr(32062), "", None))
        row = min(row, len(rows)-1)
        summary = tr(32107 if reviewing else 32106).format(len(shortlist))
        if last:
            summary += " · " + tr(32063).format(page+1, last+1)
        if reviewing:
            actions = ((tr(32205), "mark"), (tr(32230), "paths")) if shortlist else ()
        else:
            actions = ((tr(32206), "mark"), (tr(32098), "review"), (tr(32230), "paths"))
            if can_compare:
                actions = ((tr(32216), "compare"),) + actions
        answer = select_results(ADDON.getAddonInfo("path"), title, summary,
                                [(label, detail, name) for _, label, detail, name, _ in rows],
                                actions, selected=row, focus=focus, file_pane=True, evidence=evidence)
        if answer is None:
            return
        action, row, focus = answer
        key, _, _, _, file = rows[row]
        if action == "back":
            return
        if action == "compare" and file:
            compare_files((key, file), entries, evidence, refresh, find_art)
        elif action == "paths" and file:
            show_match(tr(32230), file.full(tr))
        elif action == "review":
            browse_review(tr(32098), None, shortlist, shortlist_checks=shortlist_checks)
        elif action == "mark" and isinstance(key, tuple):
            if key in shortlist:
                del shortlist[key]
                shortlist_checks.pop(key, None)
                if reviewing and not shortlist:
                    focus = LIST
            elif not reviewing:
                shortlist[key] = current[start+row-int(page>0)]
                shortlist_checks[key] = inspect
        elif action == "row":
            if key == "next":
                page, row = page+1, 1
            elif key == "previous":
                page, row = page-1, PAGE_SIZE-1+int(page-1>0)
            elif isinstance(key, tuple):
                callback = shortlist_checks[key] if reviewing else inspect
                callback(key)


def inspect_group(review, keys, locate, evidence, detail, *, shared=(), roots=(),
                  scan_complete=True, signatures=None):
    """Keep the marked entry's group as context even from the shortlist."""
    def inspect(key):
        row = keys.index(key)
        raw, label = locate(row)
        review.cleanup(raw, label, evidence, len(keys) - 1,
                       lambda i: locate(i + (i >= row)), details=detail(row), shared=key in shared, media_roots=roots,
                       scan_complete=scan_complete, scan_signature=(signatures or {}).get(raw))
    return inspect


def quick(review):
    progress = xbmcgui.DialogProgress()
    progress.create(tr(32001), tr(32005))
    raw_paths, indexed_art = {}, {}
    try:
        movies = read_movies(rpc, cancelled=progress.iscanceled, review_paths=raw_paths, review_art=indexed_art)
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
    shortlist = {}
    shortlist_checks = {}
    shared = {("movie", j) for group in report["same_path"] for j in group}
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
        groups = sorted(report[key], key=lambda ids: (
            index[ids[0]]["title"].casefold(), index[ids[0]].get("year") or 0, ids))
        note = tr(notes[number])
        def item(i):
            ids = groups[i]
            movie = index[ids[0]]
            return (tr(32091).format(plain(movie["title"]), movie.get("year") or tr(32008), len(ids)),
                    preview_paths(note, (index[j].get("display_path") for j in ids)))
        def group(i):
            ids = groups[i]
            # Library entries can share a path.
            entries = [(("movie", j), movie_file(index[j], raw_paths.get(j))) for j in ids]
            def locate(offset):
                j = ids[offset]
                label = shown(index[j].get("display_path")) or plain(index[j]["title"]) or tr(32008)
                return raw_paths.get(j), tr(32191).format(j, label)

            inspect = inspect_group(review, [e[0] for e in entries], locate,
                                    {32009: 32156, 32010: 32188, 32011: 32189}[number],
                                    lambda i: movie_detail(index[ids[i]], include_path=False), shared=shared)
            def verify(key):
                return file_status(raw_paths.get(key[1]), verify=True)

            def inspect_movie(key):
                j = key[1]
                raw = raw_paths.get(j)
                status = verify(key)
                parsed = file_path(raw)
                if status == UNVERIFIED and parsed is not None and parsed.remote:
                    try:
                        if review.io.verify_remote_file(parsed):
                            status = AVAILABLE
                    except (OSError, RuntimeError, ValueError):
                        pass
                if status != AVAILABLE:
                    view = movie_file(index[j], raw)
                    show_match(tr(32305), replace(view, status=status).full(tr))
                    return
                inspect(key)

            browse_review(tr(number), entries, shortlist, evidence=note,
                          inspect=inspect_movie, shortlist_checks=shortlist_checks,
                          refresh=lambda key, view: compared_movie_file(raw_paths.get(key[1]), view),
                          find_art=lambda key: selected_artwork(raw_paths.get(key[1]), indexed_art.get(key[1], ())))
        def searchable(i):
            return " ".join(f'{index[j]["title"]} {index[j].get("year") or ""}' for j in groups[i])
        def known(i):
            return {r for j in groups[i] if (r := resolution(index[j]))}
        browse_report(tr(number), tr(32072).format(len(groups)), len(groups),
                      item, group, redacted, private, search_text=searchable, search_label=32119,
                      facets=((32110, lambda i: len(known(i)) > 1),
                              (32111, lambda i: any(h >= 1080 for _, h in known(i))),
                              (32112, lambda i: any(h >= 2160 for _, h in known(i)))),
                      redact_group=lambda i: export_report("quick", export_data, sources, key, len(groups[i])))

    browse_report(tr(32001), tr(32094).format(len(movies)), len(categories),
                  lambda i: (f"{tr(categories[i][1])} ({len(report[categories[i][0]])})",
                             tr(notes[categories[i][1]])), choose, redacted, private,
                  review=lambda: browse_review(tr(32098), None, shortlist, shortlist_checks=shortlist_checks),
                  initial=next((i for i, (key, _) in enumerate(categories) if report[key]), 0))


def choose_roots():
    def choose():
        return pick_folder(D, KodiIO(), tr(32017), scan_label=tr(32073),
                           up_label=tr(32074), unavailable_label=tr(32075),
                           browse_sources_label=tr(32076), browse_drives_label=tr(32077))

    first = choose()
    roots = [first] if first else []
    focus = 0
    while roots:
        actions = [tr(32081).format(len(roots)), tr(32080)]
        paths = [tr(32082).format(shown(p)) for p in roots]
        selected = D.select(tr(32079), actions + paths, preselect=focus)
        if selected < 0:
            return []
        if selected == 0:
            return roots
        if selected == 1:
            source = choose()
            if source and source not in roots:
                roots.append(source)
            focus = 0 if source else 1
        elif selected < len(actions) + len(paths):
            del roots[selected - len(actions)]
            focus = 0
    return []


def skip_extras_setting():
    try:
        return ADDON.getSettings().getBool("skip_extras") is True
    except (AttributeError, RuntimeError, TypeError):
        return False


def full(review):
    roots = choose_roots()
    if not roots:
        return

    progress = xbmcgui.DialogProgress()
    progress.create(tr(32002), tr(32020))
    def update(stage, n, total):
        if stage == "inventory":
            progress.update(0, tr(32021).format(n))
        else:
            progress.update(min(99, int(100*n/max(total,1))), tr(32022).format(n,total))
    raw_paths, signatures = {}, {}
    try:
        result = scan_files(roots, KodiIO(), progress.iscanceled, update,
                            review_paths=raw_paths, review_signatures=signatures,
                            skip_extras=skip_extras_setting())
    finally:
        progress.close()
    label = tr({"complete": 32023, "partial": 32024, "cancelled": 32025}[result["state"]])
    shortlist = {}
    shortlist_checks = {}
    groups, possible = result["groups"], result["possible"]
    summary = tr(32026).format(label, result["found"], result["hashed"],
                              len(groups), result["warning_count"])
    if result["extras_skipped"]:
        summary += " · " + tr(32274).format(result["extras_skipped"])
    reasons = {"entry_limit":32032,"depth_limit":32033,"unavailable_folder":32034,
               "unreadable_file":32035,"changed_file":32036,"unverified_read":32037,
               "read_failed":32038,"unverified_folder":32350}
    sources = {source_type(root) for root in roots}
    export_data = {k: result[k] for k in ("state", "found", "hashed", "warning_count")}
    export_data.update(exact=len(groups), possible=len(possible),
                       warning_codes=[reason for _,reason in result["warnings"]])

    def redacted():
        export_report("full", export_data, sources)

    def private():
        export_private("full", result, roots=roots)

    def inspect_paths(entries, path_at, evidence, detail):
        def locate(i):
            path = path_at(i)
            return raw_paths.get(path), shown(path)
        raw = [raw_paths.get(path_at(i)) for i in range(len(entries))]
        identities = [signatures.get(path, ())[3:5] if path and path.startswith("/") and not path.startswith("//")
                      else () for path in raw]
        counts = Counter(identity for identity in identities if len(identity) == 2 and all(identity))
        shared = {entry[0] for entry, identity in zip(entries, identities) if counts[identity] > 1}
        return inspect_group(review, [entry[0] for entry in entries], locate, evidence, detail, roots=tuple(roots),
                             signatures=signatures, shared=shared, scan_complete=result["state"] == "complete")

    def scanned_file(path, size):
        unknown = tr(32008)
        return make_file_view(path, raw_paths.get(path), unknown, ((32218, readable_size(size)),), unknown)

    def exact_list():
        def item(i):
            g = groups[i]
            return (tr(32030).format(short_file(g["paths"][0]), len(g["paths"]), g["size"]),
                    preview_paths(tr(32067), g["paths"]))
        def detail(i):
            g = groups[i]
            size = readable_size(g["size"])
            entries = [(("exact", i, j), scanned_file(path, g["size"]))
                       for j, path in enumerate(g["paths"])]
            browse_review(tr(32003), entries, shortlist,
                          evidence=tr(32067),
                          inspect=inspect_paths(entries, g["paths"].__getitem__, 32187, lambda _: size),
                          shortlist_checks=shortlist_checks,
                          find_art=lambda key: scanned_artwork(raw_paths.get(g["paths"][key[-1]])))
        browse_report(tr(32003), tr(32072).format(len(groups)), len(groups),
                      item, detail, redacted, private, search_label=32116,
                      search_text=lambda i: " ".join(groups[i]["paths"]),
                      redact_group=lambda i: export_report("full", export_data, sources, "exact", len(groups[i]["paths"])))

    def possible_list():
        def item(i):
            g = possible[i]
            year = str(g["year"]) if g["year"] else tr(32045)
            return (tr(32041).format(plain(g["title"]), year, len(g["files"])),
                    preview_paths(tr(32042 if g["year"] else 32043), (p for p, _ in g["files"])))
        def detail(i):
            g = possible[i]
            entries = [(("possible", i, j), scanned_file(path, size))
                       for j, (path, size) in enumerate(g["files"])]
            browse_review(tr(32040), entries, shortlist,
                          evidence=tr(32042 if g["year"] else 32043),
                          inspect=inspect_paths(entries, lambda j: g["files"][j][0], 32190,
                                                lambda j: readable_size(g["files"][j][1])),
                          shortlist_checks=shortlist_checks,
                          find_art=lambda key: scanned_artwork(raw_paths.get(g["files"][key[-1]][0])))
        browse_report(tr(32040), tr(32072).format(len(possible)), len(possible),
                      item, detail, redacted, private, search_label=32116,
                      search_text=lambda i: possible[i]["title"] + " " + " ".join(p for p, _ in possible[i]["files"]),
                      redact_group=lambda i: export_report("full", export_data, sources,
                          "filename_year" if possible[i]["year"] else "filename_no_year", len(possible[i]["files"])))

    scope = tr(32083).format(len(roots))
    def warnings_list():
        warnings = "\n".join(f"{plain(path)}: {tr(reasons[reason])}" for path,reason in result["warnings"])
        if result["warning_count"] > len(result["warnings"]):
            warnings += "\n" + tr(32031)
        D.textviewer(tr(32027), summary + "\n\n" + scope + "\n" + "\n".join(plain(display_path(p)) for p in roots) + "\n\n" + (warnings or tr(32071)), usemono=False)

    options = (
        (tr(32068).format(len(groups)), tr(32067)),
        (tr(32039).format(len(possible)), tr(32069)),
        (tr(32027), scope + "\n\n" + tr(32070)),
    )
    browse_report(tr(32002), summary, len(options), options.__getitem__,
                  lambda i: (exact_list, possible_list, warnings_list)[i](), redacted, private,
                  review=lambda: browse_review(tr(32098), None, shortlist, shortlist_checks=shortlist_checks),
                  initial=0 if groups else 1 if possible else 2 if result["warning_count"] else 0)


def main():
    def select(title, summary, rows, actions, **kwargs):
        return select_results(ADDON.getAddonInfo("path"), title, summary, rows, actions, **kwargs)
    review = ReadOnlyReview(D, tr, select, xbmcgui.DialogProgress, KodiIO(shows_hidden_files), video_sources,
                            lambda key: ADDON.getSettings().getString(key))

    def export_health(root, result):
        export_report("health", result, {source_type(root.path)})

    def tools_menu():
        tools = [(32167, lambda: review.health(export_health)),
                 (32208, lambda: D.textviewer(tr(32208), tr(32209), usemono=False))]
        choice = 0
        while True:
            choice = D.select(tr(32202), [tr(label) for label, _ in tools], preselect=choice)
            if not 0 <= choice < len(tools):
                return
            tools[choice][1]()

    choices = [(32001, 32078, lambda: quick(review)), (32002, 32210, lambda: full(review)),
               (32202, 32211, tools_menu)]
    selected = 0
    while True:
        answer = select(tr(32000), tr(32212), [(tr(label), tr(scope)) for label, scope, _ in choices], (),
                        selected=selected)
        if answer is None:
            return
        _, selected, _ = answer
        choices[selected][2]()


if __name__ == "__main__":
    main()
