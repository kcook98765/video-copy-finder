"""The manual read-only tools. Keep raw paths out of dialog labels and reports."""
from dry_run import OPERATIONS, ignored_setting, plan_dry_run, render_developer, render_summary
from folder_inspection import (BYTES_PER_MB, HEALTH_LIMIT, PREVIEW_LIMIT, TOP,
                               InspectionError, artwork_over, candidate_folder,
                               entry_category, folder_health, folder_path, overlap)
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
    def __init__(self, dialog, translate, select, progress, io, video_sources, read_setting=lambda _: None):
        self.dialog = dialog
        self.tr = translate
        self.select = select
        self.progress = progress
        self.io = io
        self.video_sources = video_sources
        self.read_setting = read_setting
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
        before = tuple(self.mappings)
        focus = 0
        while True:
            options = [tr(32127)] + [tr(32128).format(shown(s.path), shown(t.path)) for s, t in self.mappings]
            choice = self.dialog.select(title, options, preselect=min(focus, len(options) - 1))
            if not 0 <= choice < len(options):
                return tuple(self.mappings) != before
            focus = choice
            if choice:
                if self.dialog.yesno(title, tr(32129).format(options[choice])):
                    del self.mappings[choice - 1]
                continue
            self._add_mapping()

    def _add_mapping(self):
        tr = self.tr
        source = self._choose_folder(tr(32130))
        if source is None:
            return False
        target = self._choose_folder(tr(32131))
        if target is None:
            return False
        others = [(s, t) for s, t in self.mappings if source.relative_to(s) != ()]
        if overlap(source, target) or any(overlap(s, target) or overlap(source, t) for s, t in others):
            self.dialog.ok(tr(32126), tr(32157))
        elif len(others) >= 32:
            self.dialog.ok(tr(32126), tr(32132))
        else:
            self.mappings[:] = others + [(source, target)]
            return True
        return False

    def _reference(self, count, reference_at, current):
        """Browse bounded pages. Back keeps the current choice."""
        tr, size = self.tr, 50
        page = current // size if current is not None else 0
        while True:
            start = page * size
            end = min(start + size, count)
            labels = [tr(32153)] + [reference_at(i)[1] for i in range(start, end)]
            entries = end - start
            if page:
                labels.append(tr(32057))
            if end < count:
                labels.append(tr(32058))
            focus = 1 + current - start if current is not None and start <= current < end else 0
            selected = self.dialog.select(tr(32214), labels, preselect=focus)
            if selected < 0:
                return current
            if selected == 0:
                return None
            if 1 <= selected <= entries:
                return start + selected - 1
            if page and selected == entries + 1:
                page -= 1
            elif end < count and selected == len(labels) - 1:
                page += 1
            else:
                return current

    def cleanup(self, raw, label, evidence, reference_count, reference_at, *, details="", shared=False, media_roots=(),
                scan_complete=False, scan_signature=None):
        tr, title = self.tr, self.tr(32120)
        try:
            path = folder_path(raw)
        except InspectionError:
            path = None
        chosen, focus = None, 100
        while True:
            reference = reference_at(chosen) if chosen is not None else None
            same_path = False
            if reference and reference[0] and path:
                try:
                    same_path = path.relative_to(folder_path(reference[0])) == ()
                except InspectionError:
                    same_path = raw == reference[0]
            lines = [tr(32154).format(label), tr(32155).format(reference[1] if reference else tr(32153)),
                     tr(evidence)]
            if (shared or same_path) and evidence != 32156:
                lines.append(tr(32156))
            if details:
                lines.append(details)
            if not path:
                lines.append(tr(32183))
            actions = []
            if path:
                actions.append((tr(32124), "inventory"))
            if reference_count:
                actions.append((tr(32152), "reference"))
            actions.append((tr(32234), "actions"))
            answer = self.select(title, tr(32184 if path else 32212), [(label, "\n\n".join(lines))],
                                 actions, focus=focus)
            if answer is None or answer[0] == "back":
                return
            action, _, focus = answer
            if action == "reference" and reference_count:
                chosen = self._reference(reference_count, reference_at, chosen)
            elif path and action in ("row", "inventory"):
                self._check_folder(path)
            elif action == "actions":
                self._file_actions(raw, matched_bytes=evidence == 32187, scan_complete=scan_complete,
                                   scan_signature=scan_signature, shared=shared,
                                   reference=(reference[0] or "") if reference else None, media_roots=media_roots)

    def _file_actions(self, raw, **inputs):
        tr, selected = self.tr, 0
        choices = tuple(OPERATIONS)
        details = {"delete": 32269, "move": 32270}
        rows = [(tr(OPERATIONS[operation][0]), tr(details[operation])) for operation in choices]
        while True:
            answer = self.select(tr(32234), tr(32235), rows, (), selected=selected)
            if answer is None or answer[0] != "row":
                return
            _, selected, _ = answer
            self._review_plan(choices[selected], raw, inputs)

    def _review_plan(self, operation, raw, inputs):
        tr = self.tr
        title = tr(OPERATIONS[operation][0])
        while True:
            progress = self.progress()
            progress.create(title, tr(32185))

            def check():
                if progress.iscanceled():
                    raise InterruptedError

            try:
                plan = plan_dry_run(operation, raw, self.io, matched_bytes=inputs["matched_bytes"],
                                    scan_complete=inputs["scan_complete"], scan_signature=inputs["scan_signature"],
                                    shared=inputs["shared"], reference=inputs["reference"],
                                    mappings=self.mappings, media_roots=inputs["media_roots"],
                                    video_sources=self.video_sources, check=check,
                                    setting_ignored=ignored_setting(operation, self.read_setting))
            except InterruptedError:
                return
            finally:
                progress.close()
            actions = [(tr(32240), "confirm"), (tr(32246), "developer")]
            if operation == "move" and not {32252, 32255, 32261}.intersection(plan.blockers):
                actions.append((tr(32126), "setup"))
            actions.append((tr(32059), "back"))
            focus = 200
            while True:
                answer = self.select(title, tr(32247), [(title, render_summary(plan, tr))], actions, focus=focus)
                if answer is None or answer[0] == "back":
                    return
                action, _, focus = answer
                if action == "confirm":
                    self.dialog.ok(title, tr(32238 if plan.blockers else 32268) + "\n" + tr(32241))
                    return
                if action == "developer":
                    self.dialog.textviewer(tr(32246), render_developer(plan, tr), usemono=True)
                elif action == "setup" and self.setup():
                    break

    def _check_folder(self, path):
        tr = self.tr
        heading = tr(32124)
        progress = self.progress()
        progress.create(heading, tr(32185))

        def check():
            if progress.iscanceled():
                raise InterruptedError

        try:
            snapshot = candidate_folder(path, self.io, check)
            body = self._inventory(path, snapshot)
        except InterruptedError:
            body = tr(32186)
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
                if names:
                    lines.append(f"{tr(CATEGORIES[category])} ({len(names)})")
                    lines.extend(f"  {name}" for name in names)
            if snapshot.state == "complete" and not any(grouped.values()):
                lines.append(tr(32215))
        lines.append(tr(32166).format(PREVIEW_LIMIT))
        if path.windows:
            lines.append(tr(32199))
        return "\n".join(lines)

    def _art_filters(self, title, body, result):
        tr = self.tr
        presets = (1, 2, 5, 10, 25, 50)
        options = [tr(32282).format(mb) for mb in presets] + [tr(32283)]
        focus = 0
        while True:
            choice = self.dialog.select(tr(32281), options, preselect=focus)
            if not 0 <= choice < len(options):
                return
            focus = choice
            if choice < len(presets):
                mb = presets[choice]
            else:
                value = self.dialog.numeric(0, tr(32284))
                if not value:
                    continue
                try:
                    mb = int(value)
                except ValueError:
                    mb = 0
                if not 1 <= mb <= 1000000:
                    self.dialog.ok(title, tr(32291))
                    continue
            count, rows = artwork_over(result, mb)
            report = [*body, "", tr(32282).format(mb),
                      tr(32285).format(len(rows), count)]
            if rows:
                report += [tr(32288).format(size, plain(path)) for size, path in rows]
            else:
                report.append(tr(32286))
            self.dialog.textviewer(title, "\n".join(report), usemono=False)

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
        if result["root_art_size"] is not None:
            size = result["root_art_size"]
            body.append(tr(32287).format(size / BYTES_PER_MB, size))
        body.append(tr(32289))
        header = body[:]
        if result["art"]:
            body += ["", tr(32173).format(TOP), *[f"{size:,} B · {plain(path)}" for size, path in result["art"]]]
        for key, label in (("art_folders", 32174), ("folders", 32175)):
            ranked = [tr(32290).format(art / BYTES_PER_MB, art, size, plain(path)) for size, art, path in result[key]
                      if key == "folders" or art]
            if ranked:
                body += ["", tr(label).format(TOP), *ranked]
        if result["warnings"]:
            body += ["", tr(32172).format(result["warning_count"])]
            body += [f"{plain(path)} · {tr(REASONS[reason])}" for path, reason in result["warnings"]]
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
        focus = 0
        while True:
            choice = self.dialog.select(title, [tr(32280), tr(32281)], preselect=focus)
            if choice == 0:
                self.dialog.textviewer(title, "\n".join(body), usemono=False)
            elif choice == 1:
                self._art_filters(title, header, result)
            else:
                return
            focus = choice
