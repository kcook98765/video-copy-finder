"""The manual read-only tools. Keep raw paths out of dialog labels and reports."""
from folder_inspection import (HEALTH_LIMIT, PREVIEW_LIMIT, TOP, InspectionError, candidate_folder,
                               entry_category, folder_health, folder_path, holding_preview, overlap)
from paths import display_path, plain

REASONS = {"limit": 32133, "depth": 32134, "unavailable": 32135, "unsafe": 32136,
           "unsupported": 32137, "changed": 32138, "empty_network": 32139,
           "ambiguous": 32140, "candidate": 32141, "visibility": 32192,
           "windows_metadata": 32193, "windows_unsafe": 32194, "windows_identity": 32195,
           "windows_name": 32196, "windows_ancestor_limit": 32197, "windows_handle": 32201}
CATEGORIES = {"subtitles": 32142, "nfo": 32143, "art": 32144, "extras": 32145,
              "videos": 32146, "directories": 32147, "extra_dirs": 32148, "unknown": 32149}
STATES = {"complete": 32023, "partial": 32024, "cancelled": 32025,
          "truncated": 32150, "unverified": 32151}


def shown(path):
    return plain(display_path(path))


class ReadOnlyReview:
    def __init__(self, dialog, translate, select, progress, io, video_sources):
        self.dialog = dialog
        self.tr = translate
        self.select = select
        self.progress = progress
        self.io = io
        self.video_sources = video_sources
        self.mappings = []

    def _choose_folder(self, title):
        mode = self.dialog.select(title, [self.tr(32076), self.tr(32077)])
        if mode not in (0, 1):
            return None
        raw = self.dialog.browseSingle(0, title, "video" if mode == 0 else "")
        if raw:
            try:
                return folder_path(raw)
            except InspectionError as error:
                self.dialog.ok(title, self.tr(REASONS[error.args[0]]))
        return None

    def setup(self):
        tr, title = self.tr, self.tr(32126)
        while True:
            options = [tr(32127)] + [tr(32128).format(shown(s.path), shown(t.path)) for s, t in self.mappings]
            choice = self.dialog.select(title, options, preselect=0)
            if not 0 <= choice < len(options):
                return
            if choice:
                if self.dialog.yesno(title, tr(32129).format(options[choice])):
                    del self.mappings[choice - 1]
                continue
            source = self._choose_folder(tr(32130))
            if source is None:
                continue
            target = self._choose_folder(tr(32131))
            if target is None:
                continue
            others = [(s, t) for s, t in self.mappings if source.relative_to(s) != ()]
            if (overlap(source, target) or any(overlap(s, target) or overlap(source, t) for s, t in others)):
                self.dialog.ok(title, tr(32157))
            elif len(others) >= 32:
                self.dialog.ok(title, tr(32132))
            else:
                self.mappings[:] = others + [(source, target)]

    def _reference(self, count, reference_at):
        """Use bounded pages and require a choice even for a two-entry group."""
        if not count:
            return True, None
        tr, page, size = self.tr, 0, 50
        while True:
            start = page * size
            end = min(start + size, count)
            refs = [reference_at(i) for i in range(start, end)]
            labels = [tr(32153)] + [label for _, label in refs]
            if page:
                labels.append(tr(32057))
            if end < count:
                labels.append(tr(32058))
            selected = self.dialog.select(tr(32152), labels, preselect=0)
            if selected < 0:
                return False, None
            if selected == 0:
                return True, None
            if 1 <= selected <= len(refs):
                return True, refs[selected - 1]
            if page and selected == len(refs) + 1:
                page -= 1
            elif end < count and selected == len(labels) - 1:
                page += 1
            else:
                return False, None

    def cleanup(self, raw, label, evidence, reference_count, reference_at, *, shared=False, media_roots=()):
        tr, title = self.tr, self.tr(32120)
        proceed, reference = self._reference(reference_count, reference_at)
        if not proceed:
            return
        try:
            path = folder_path(raw)
        except InspectionError:
            path = None
        lines = [tr(32154).format(label), tr(32155).format(reference[1] if reference else tr(32153)), tr(evidence)]
        if shared and evidence != 32156:
            lines.append(tr(32156))
        if reference and reference[0] and raw:
            try:
                same_path = path and path.relative_to(folder_path(reference[0])) == ()
            except InspectionError:
                same_path = False
            if reference[0] == raw or same_path:
                if not shared and evidence != 32156:
                    lines.append(tr(32156))
                shared = True
        lines.append(tr(32182) if path else tr(32183))
        focus = 100
        while True:
            actions = ((tr(32124), "inventory" if path else None),
                       (tr(32125), "holding" if path and not shared else None),
                       (tr(32104), None), (tr(32059), "back"))
            answer = self.select(title, tr(32184), [(label, "\n\n".join(lines))], actions, focus=focus)
            if answer is None or answer[0] == "back":
                return
            action, _, focus = answer
            if action not in ("inventory", "holding") or path is None or (action == "holding" and shared):
                continue
            progress = self.progress()
            progress.create(title, tr(32185))
            def check():
                if progress.iscanceled():
                    raise InterruptedError
            try:
                snapshot = candidate_folder(path, self.io, check)
                if action == "holding" and snapshot.state == "complete":
                    roots = [*media_roots, *self.video_sources()]
                    if reference and reference[0]:
                        try:
                            roots.append(folder_path(reference[0]).parent().path)
                        except InspectionError:
                            roots.append(None)
                    status, dest = holding_preview(path, self.mappings, roots, self.io, check)
                    if candidate_folder(path, self.io, check) != snapshot:
                        status = "source_changed"
                    code = {"overlap": 32157, "unknown": 32158, "not_listed": 32159, "conflict": 32160,
                            "unmapped": 32161, "ambiguous": 32140, "source_changed": 32162,
                            "windows_alias": 32198}.get(status, REASONS.get(status, 32158))
                    heading = tr(32125)
                    outcome = tr(code)
                    if status in REASONS:
                        outcome = tr(32158) + "\n" + outcome
                    body = "\n\n".join([shown(dest.path) if dest else tr(32151), outcome, tr(32163)])
                else:
                    heading = tr(32124)
                    body = self._inventory(path, snapshot)
            except InterruptedError:
                heading, body = title, tr(32186)
            finally:
                progress.close()
            self.dialog.textviewer(heading, body, usemono=False)

    def _inventory(self, path, snapshot):
        tr = self.tr
        lines = [shown(path.parent().path), tr(STATES[snapshot.state])]
        if snapshot.reason:
            lines.extend([tr(32164), tr(REASONS[snapshot.reason])])
        if snapshot.entries:
            grouped = {category: [] for category in CATEGORIES}
            for entry in snapshot.entries:
                if not (entry.kind == "file" and path.key(entry.name) == path.key(path.parts[-1])):
                    grouped[entry_category(entry)].append(plain(entry.name))
            for category, names in grouped.items():
                lines.append(f"{tr(CATEGORIES[category])} ({len(names)})")
                lines.extend(f"  {name}" for name in names)
        elif snapshot.state == "complete":
            lines.append(tr(32165))
        lines.append(tr(32166).format(PREVIEW_LIMIT))
        if path.windows:
            lines.append(tr(32199))
        return "\n".join(lines)

    def health(self):
        tr, title = self.tr, self.tr(32167)
        root = self._choose_folder(title)
        if root is None:
            return
        hints = not (root.remote or root.windows) and self.dialog.yesno(title, tr(32168))
        progress = self.progress()
        progress.create(title, tr(32185))
        try:
            result = folder_health(root, self.io, progress.iscanceled,
                                   lambda n, total: progress.update(min(99, 100 * n // total),
                                                                    tr(32169).format(n, total)),
                                   hints=hints)
        finally:
            progress.close()
        body = [shown(root.path), tr(STATES[result["state"]]), tr(32170).format(*result["counts"])]
        if result["state"] != "complete":
            body.append(tr(32171))
        if result["warnings"]:
            body += [f"{plain(path)} · {tr(REASONS[reason])}" for path, reason in result["warnings"]]
            body.append(tr(32172).format(result["warning_count"]))
        body += ["", tr(32173).format(TOP), *[f"{size:,} B · {plain(path)}" for size, path in result["art"]]]
        for key, label in (("art_folders", 32174), ("folders", 32175)):
            body += ["", tr(label).format(TOP)]
            body += [tr(32176).format(size, art, plain(path)) for size, art, path in result[key]
                     if key == "folders" or art]
        if root.remote:
            body += ["", tr(32181)]
        elif root.windows:
            body += ["", tr(32199), tr(32200)]
        elif hints and result["state"] == "complete":
            for kind, label in (("likely", 32177), ("uncertain", 32178)):
                body += ["", tr(label).format(result["sidecar_counts"][kind])]
                body += [f"{size:,} B · {plain(path)}" for size, path in result["sidecars"][kind]]
            body.append(tr(32179))
        body.append(tr(32180).format(HEALTH_LIMIT))
        self.dialog.textviewer(title, "\n".join(body), usemono=False)
