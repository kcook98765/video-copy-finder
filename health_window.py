"""Remote-friendly in-place Folder Health review."""
import os

import xbmcgui

from folder_inspection import BYTES_PER_MB
from health_artwork import PAGE, Preview, artwork_label, matching
from paths import plain

LIST, CHANGE, RESET, PREVIOUS, NEXT, SUMMARY, FOLDERS, EXPORT = 100, 200, 201, 202, 203, 204, 205, 206
BACK = {9, 10, 92, 216, 247}
PRESETS = (1, 2, 5, 10, 25, 50)


class HealthWindow(xbmcgui.WindowXMLDialog):
    def onInit(self):
        self.getControl(10).setLabel(self.title)
        self.getControl(11).setLabel(self.root_label)
        self.getControl(13).setLabel(self.counts)
        self.getControl(19).setLabel(self.roles)
        self.getControl(18).setLabel(self.tr(32348))
        for cid, label in ((CHANGE, 32340), (RESET, 32341), (PREVIOUS, 32342),
                           (NEXT, 32343), (SUMMARY, 32280), (FOLDERS, 32360), (EXPORT, 32362)):
            self.getControl(cid).setLabel(self.tr(label))
        self.minimum = None
        self.page = 0
        self.index = None
        self.refresh()

    def refresh(self):
        tr = self.tr
        rows = matching(self.rows, self.minimum)
        pages = max(1, (len(rows) + PAGE - 1) // PAGE)
        self.page = min(self.page, pages - 1)
        offset = self.page * PAGE
        self.page_rows = rows[offset:offset + PAGE]
        listing = self.getControl(LIST)
        listing.reset()
        for row in self.page_rows:
            item = xbmcgui.ListItem(label=artwork_label(row), label2=f"{row.size / BYTES_PER_MB:,.2f} MB")
            listing.addItem(item)
        if self.page_rows:
            listing.selectItem(0)
        label = tr(32341) if self.minimum is None else tr(32282).format(self.minimum)
        self.getControl(14).setLabel(tr(32345).format(label, len(self.page_rows), len(rows), self.page + 1, pages))
        self.index = None
        self.focus_preview()
        self.setFocusId(LIST if self.page_rows else EXPORT)

    def focus_preview(self):
        position = self.getControl(LIST).getSelectedPosition()
        valid = 0 <= position < len(self.page_rows)
        if valid and self.index == position:
            return
        self.index = position if valid else None
        image = self.getControl(15)
        image.setImage("")
        self.preview.clear()
        if valid:
            row = self.page_rows[position]
            detail = self.tr(32288).format(row.size, plain(row.label))
            preview = self.preview.load(row)
            image.setImage(preview or "")
            status = ("" if preview else self.tr(32349 if row.path.remote or row.path.windows else 32346))
        else:
            detail, status = "", self.tr(32286)
        self.getControl(16).setText(detail)
        self.getControl(17).setLabel(status)

    def onClick(self, cid):
        if cid == CHANGE:
            labels = [self.tr(32282).format(value) for value in PRESETS] + [self.tr(32283)]
            old = PRESETS.index(self.minimum) if self.minimum in PRESETS else (len(PRESETS) if self.minimum else 0)
            choice = self.dialog.select(self.tr(32340), labels, preselect=old)
            if choice == len(PRESETS):
                try:
                    value = int(self.dialog.numeric(0, self.tr(32284)))
                except (TypeError, ValueError):
                    return
                if not 1 <= value <= 1_000_000:
                    self.dialog.ok(self.title, self.tr(32291))
                    return
            elif 0 <= choice < len(PRESETS):
                value = PRESETS[choice]
            else:
                return
            self.minimum, self.page = value, 0
            self.refresh()
        elif cid == RESET:
            self.minimum, self.page = None, 0
            self.refresh()
        elif cid in (PREVIOUS, NEXT):
            new = self.page + (1 if cid == NEXT else -1)
            if 0 <= new and new * PAGE < len(matching(self.rows, self.minimum)):
                self.page = new
                self.refresh()
        elif cid == SUMMARY:
            self.dialog.textviewer(self.title, self.report, usemono=False)
        elif cid == FOLDERS:
            self.browse_folders()
        elif cid == EXPORT:
            self.export_report()
        elif cid == LIST:
            self.focus_preview()

    def browse_folders(self):
        page = 0
        while True:
            start = page * PAGE
            folders = self.folders[start:start + PAGE]
            if not folders:
                self.dialog.ok(self.tr(32360), self.tr(32363))
                return
            items = [plain(folder.label) for folder in folders]
            if page:
                items.append(self.tr(32057))
            more = start + len(folders) < len(self.folders)
            if more:
                items.append(self.tr(32058))
            choice = self.dialog.select(self.tr(32360), items)
            if choice < 0:
                return
            if choice < len(folders):
                self.dialog.textviewer(self.tr(32360), self.folder_detail(folders[choice]), usemono=False)
            elif page and choice == len(folders):
                page -= 1
            elif more and choice == len(items) - 1:
                page += 1
            else:
                return

    def onAction(self, action):
        action_id = action.getId()
        if action_id in BACK:
            self.close()
        elif action_id in (3, 4, 5, 6) and self.getFocusId() == LIST and self.page_rows:
            listing = self.getControl(LIST)
            increment = {3: -1, 4: 1, 5: -10, 6: 10}[action_id]
            listing.selectItem(max(0, min(len(self.page_rows)-1, (self.index or 0) + increment)))
            self.focus_preview()
        elif self.page_rows:
            self.focus_preview()


def browse(title, root_label, counts, result, report, dialog, translate, io, *, roles, folder_detail, export):
    window = HealthWindow("VideoCopyFinderHealth.xml", os.path.dirname(__file__), "Default", "1080i")
    window.title, window.root_label, window.counts = title, root_label, counts
    window.rows, window.report = result["art_rows"], report
    window.roles, window.folders, window.folder_detail = roles, result["folder_rows"], folder_detail
    window.export_report = export
    window.dialog, window.tr = dialog, translate
    preview = window.preview = Preview(io)
    try:
        window.doModal()
    finally:
        preview.close()
        del window
