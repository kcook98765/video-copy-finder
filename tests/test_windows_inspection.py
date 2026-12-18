"""Exercise the Windows-only metadata adapter without a Windows disk or network share."""
from contextlib import contextmanager
import ntpath
import stat
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from folder_inspection import (InspectionError, PREVIEW_LIMIT, candidate_folder, folder_health, folder_path,
                               holding_preview, stable_folder)
from tests.test_folder_inspection import adapter
import windows_inspection


def metadata(inode, *, directory=False, volume=7, attrs=None, mtime=9, size=0):
    if attrs is None:
        attrs = stat.FILE_ATTRIBUTE_DIRECTORY if directory else stat.FILE_ATTRIBUTE_ARCHIVE
    return dict(st_mode=stat.S_IFDIR if directory else stat.S_IFREG, st_file_attributes=attrs,
                st_dev=volume, st_ino=inode, st_size=size, st_mtime_ns=mtime, st_ctime_ns=8, st_reparse_tag=0)


class WindowsTree:
    def __init__(self, base="C:\\"):
        self.io = adapter()
        self.base = base
        self.nodes = {base: metadata(1, directory=True)}
        self.listed = {}
        self.calls = []
        self.before_scan = lambda _: None
        self.after_scan = lambda _: None

    def read_metadata(self, path):
        self.calls.append(("metadata", path))
        if path not in self.nodes:
            raise OSError("mock media share disconnected")
        info = self.nodes[path]
        mode = windows_inspection._checked_mode(info["st_file_attributes"], info["st_reparse_tag"])
        return (info["st_size"], info["st_dev"], info["st_ino"].to_bytes(16, "little"), mode,
                info["st_file_attributes"], info["st_mtime_ns"], info["st_ctime_ns"], 7)

    @contextmanager
    def scandir(self, path):
        self.calls.append(("scandir", path))
        self.before_scan(path)
        if path not in self.nodes:
            raise OSError("mock media share disconnected")
        entries = []
        for child in self.nodes:
            if child != path and ntpath.dirname(child) == path:
                info = dict(self.nodes[child], **self.listed.get(child, {}))
                info.update(st_ino=0, st_dev=0)
                def entry_stat(*, follow_symlinks, info=info):
                    if follow_symlinks:
                        raise AssertionError("inspection must use enumeration metadata only")
                    return SimpleNamespace(**info)
                entries.append(SimpleNamespace(name=ntpath.basename(child), stat=entry_stat))
        try:
            yield iter(entries)
        finally:
            self.after_scan(path)

    @contextmanager
    def use(self):
        # The stub deliberately exposes no open, write, access, rename or delete APIs.
        with patch.object(windows_inspection, "os", self), \
                patch.object(windows_inspection, "_read_metadata", self.read_metadata), \
                patch.dict(self.io.inspect.__globals__, os=SimpleNamespace(name="nt")):
            yield self.io


class WindowsInspection(unittest.TestCase):
    def test_drive_and_unc_metadata_inventory_and_health(self):
        for base in ("C:\\", "\\\\NAS\\Share\\"):
            with self.subTest(base=base):
                tree = WindowsTree(base)
                media = base + "Films"
                tree.nodes.update({
                    media: metadata(2, directory=True),
                    media + r"\Title.mkv": metadata(3, size=16),
                    media + r"\poster.jpg": metadata(4, size=500),
                    media + r"\Other Film.nfo": metadata(5, size=4),
                    media + r"\Art": metadata(6, directory=True),
                    media + r"\Art\Background.png": metadata(7, size=1000),
                    media + r"\Empty": metadata(8, directory=True),
                })
                recorded = {name: dict(info) for name, info in tree.nodes.items()}
                with tree.use() as io:
                    snapshot = candidate_folder(folder_path(media + r"\Title.mkv"), io)
                    self.assertEqual(snapshot.state, "complete")
                    ids = ((7, (1).to_bytes(16, "little")), (7, (2).to_bytes(16, "little")))
                    self.assertEqual(io.local_ancestry(folder_path(media)), ids)
                    empty = stable_folder(folder_path(media + r"\Empty"), io, 5)
                    self.assertEqual((empty.state, empty.entries, bool(empty.stamp)), ("complete", (), True))
                    health = folder_health(folder_path(media), io, hints=True)
                    self.assertEqual((health["state"], health["counts"]), ("complete", (2, 3)))
                    self.assertEqual([item[0] for item in health["art"]], [1000, 500])
                    self.assertEqual(health["sidecars"], {"likely": [], "uncertain": []})
                self.assertEqual(recorded, tree.nodes)

    def test_ancestor_or_entry_reparse_and_opaque_tags_stop_before_descending(self):
        path = r"C:\Films"
        for marker in (stat.FILE_ATTRIBUTE_REPARSE_POINT, stat.FILE_ATTRIBUTE_OFFLINE, 0x00400000):
            tree = WindowsTree()
            tree.nodes.update({path: metadata(2, directory=True), path + r"\Deep": metadata(3, directory=True)})
            # Reject a reported junction or placeholder before asking for a handle.
            tree.listed[path] = {"st_file_attributes": stat.FILE_ATTRIBUTE_DIRECTORY | marker}
            with self.subTest(marker=marker), tree.use() as io:
                self.assertEqual(stable_folder(folder_path(path + r"\Deep"), io, 5).reason, "windows_unsafe")
                self.assertEqual(folder_health(folder_path(tree.base), io)["warnings"][0][1], "windows_unsafe")
            self.assertNotIn(("metadata", path), tree.calls)
            self.assertNotIn(("scandir", path), tree.calls)

    def test_root_and_metadata_handles_catch_reparse_changes(self):
        base, path = "C:\\", r"C:\Films"
        tree = WindowsTree(base)
        tree.nodes[base]["st_reparse_tag"] = 0xA0000003
        with tree.use() as io:
            self.assertEqual(stable_folder(folder_path(path), io, 5).reason, "windows_unsafe")
        self.assertEqual(tree.calls, [("metadata", base)])
        tree.nodes[base]["st_reparse_tag"] = 0
        tree.nodes[path] = metadata(2, directory=True, attrs=stat.FILE_ATTRIBUTE_DIRECTORY |
                                    stat.FILE_ATTRIBUTE_REPARSE_POINT)
        tree.listed[path] = {"st_file_attributes": stat.FILE_ATTRIBUTE_DIRECTORY}
        tree.calls.clear()
        with tree.use() as io:
            self.assertEqual(stable_folder(folder_path(path), io, 5).reason, "windows_unsafe")
        self.assertIn(("metadata", path), tree.calls)
        self.assertNotIn(("scandir", path), tree.calls)

    def test_opaque_identity_metadata_or_disconnect_never_looks_empty(self):
        root = "\\\\NAS\\Share\\"
        selected = root + "Films"
        for leaf, reason in ((metadata(0, directory=True), "windows_identity"),
                             (metadata(2, directory=True, volume=0), "windows_identity"),
                             (metadata(2, directory=True, attrs=0), "windows_metadata"),
                             (metadata(2, directory=True, volume=8), "windows_identity"),
                             (None, "unavailable")):
            with self.subTest(reason=reason, leaf=leaf):
                tree = WindowsTree(root)
                if leaf is None:
                    tree.nodes.clear()
                else:
                    tree.nodes[selected] = leaf
                with tree.use() as io:
                    snap = stable_folder(folder_path(selected), io, 5)
                self.assertEqual((snap.state, snap.reason), ("unverified", reason))
                self.assertNotIn(("scandir", selected), tree.calls)

    def test_unc_disconnect_after_a_listing_keeps_only_partial_observations(self):
        root = "\\\\NAS\\Share\\"
        tree = WindowsTree(root)
        path = root + "Films"
        tree.nodes.update({path: metadata(2, directory=True), path + r"\Title.mkv": metadata(3, size=12)})
        def disconnect(current):
            if current == path:
                tree.nodes.clear()
        tree.after_scan = disconnect
        with tree.use() as io:
            snap = stable_folder(folder_path(path), io, 5)
        self.assertEqual((snap.state, snap.reason), ("partial", "unavailable"))
        self.assertEqual([entry.name for entry in snap.entries], ["Title.mkv"])

    def test_identity_and_metadata_races_abort(self):
        root = r"C:\Media"
        for field, change in (("st_ino", 21), ("st_mtime_ns", 19)):
            tree = WindowsTree()
            tree.nodes[root] = metadata(2, directory=True)
            def swap(path):
                if path == root:
                    tree.nodes[root][field] = change
            tree.after_scan = swap
            with self.subTest(field=field), tree.use() as io:
                snapshot = stable_folder(folder_path(root), io, 5)
            self.assertEqual((snapshot.state, snapshot.reason), ("partial", "changed"))

    def test_health_refuses_child_replaced_between_parent_listing_and_recursion(self):
        tree = WindowsTree()
        root, child = r"C:\Media", r"C:\Media\Sub"
        tree.nodes.update({root: metadata(2, directory=True), child: metadata(3, directory=True)})
        def update(n, _):
            if n > 1:
                tree.nodes[child]["st_ino"] = 4
        with tree.use() as io:
            result = folder_health(folder_path(root), io, update=update)
        self.assertEqual(result["warnings"], [(child, "changed")])
        self.assertNotIn(("scandir", child), tree.calls)

    def test_case_collisions_spelling_and_metadata_bounds(self):
        tree = WindowsTree()
        root = r"C:\Media"
        tree.nodes.update({root: metadata(2, directory=True), root + r"\Film.mkv": metadata(3, size=10)})
        with tree.use() as io:
            self.assertEqual(candidate_folder(folder_path(root + r"\film.mkv"), io).reason, "windows_name")
            self.assertEqual(stable_folder(folder_path(r"C:\media"), io, 5).reason, "windows_name")
            tree.nodes[root + r"\film.MKV"] = metadata(4, size=12)
            self.assertEqual(stable_folder(folder_path(root), io, 5).reason, "ambiguous")
            self.assertEqual(stable_folder(folder_path(root), io, 1).state, "truncated")
            tree.nodes.update({tree.base + f"File-{i}": metadata(100 + i) for i in range(PREVIEW_LIMIT)})
            self.assertEqual(stable_folder(folder_path(root), io, 5).reason, "windows_ancestor_limit")

    def test_health_crosses_preview_ancestry_limit_without_relisting_parent(self):
        for n in (PREVIEW_LIMIT, PREVIEW_LIMIT + 1, 308):
            tree = WindowsTree()
            root = r"C:\Movies"
            tree.nodes[root] = metadata(2, directory=True)
            for i in range(n):
                folder = root + "\\Title%03d" % i
                tree.nodes[folder] = metadata(3 + i * 2, directory=True)
                tree.nodes[folder + r"\poster.jpg"] = metadata(4 + i * 2, size=12)
            with self.subTest(n=n), tree.use() as io:
                result = folder_health(folder_path(root), io)
                self.assertEqual(result["state"], "complete")
                self.assertEqual(result["scan_counts"][:2], (n + 1, n + 1))
                self.assertEqual(result["roles"]["poster"], n)
                self.assertEqual(tree.calls.count(("scandir", root)), 2)
                child = folder_health(folder_path(folder), io, recursive=False)
                self.assertEqual(child["roles"]["poster"], 1)

    def test_health_guard_detects_replaced_directory_before_listing_it(self):
        tree = WindowsTree()
        root, child = r"C:\Movies", r"C:\Movies\Title"
        tree.nodes[root] = metadata(2, directory=True)
        tree.nodes[child] = metadata(3, directory=True)

        def update(*_):
            if tree.calls.count(("scandir", root)) == 2:
                tree.nodes[child] = metadata(4, directory=True)
        with tree.use() as io:
            result = folder_health(folder_path(root), io, update=update)
        self.assertEqual(result["warning_summary"], {"changed": 1})
        self.assertNotIn(("scandir", child), tree.calls)

    def test_windows_path_parser_rejects_alias_syntax_and_excess_utf16_units(self):
        for raw in (r"C:Movie", r"\\?\C:\Media", r"\\.\C:\Media", r"\\server", r"\\server\..\file",
                    r"\\server\share.\file", r"\\server@SSL\DavWWWRoot\file", r"\\server\pipe\test",
                    r"C:\a\\b", r"C:\a\..\b", r"C:\a\movie.mkv:stream",
                    r"C:\a\CON .txt", r"C:\a\LPT¹.nfo", r"C:\a\CONOUT$",
                    "C:\\" + "🎞" * 129, "C:\\" + "a" * 245 + "\\" + "b" * 12):
            with self.subTest(raw=raw), self.assertRaises(InspectionError):
                folder_path(raw)
        self.assertEqual(folder_path("C:/Media/").path, r"C:\Media")
        self.assertEqual(folder_path("//NAS/Share/Media/").path, r"\\NAS\Share\Media")

    def test_only_one_trailing_separator_is_removed(self):
        for plain, trailing in (("/media", "/media/"), ("smb://server/share", "smb://server/share/"),
                                ("nfs://server/share", "nfs://server/share/"), ("C:/Media", "C:/Media/"),
                                ("//NAS/Share/Media", "//NAS/Share/Media/")):
            with self.subTest(plain=plain):
                self.assertEqual(folder_path(plain), folder_path(trailing))
                with self.assertRaises(InspectionError):
                    folder_path(trailing + "/")

    def test_true_id_collision_with_an_ancestor_stops_but_distinct_full_ids_work(self):
        tree = WindowsTree()
        root, movie = r"C:\Media", r"C:\Media\Beacon.mp4"
        legacy_id = 134414961851656113
        tree.nodes.update({root: metadata(legacy_id, directory=True), movie: metadata(legacy_id, size=8)})
        with tree.use() as io:
            snapshot = candidate_folder(folder_path(movie), io)
            self.assertEqual((snapshot.state, snapshot.reason), ("partial", "windows_identity"))
            tree.nodes[movie]["st_ino"] = (1 << 96) | legacy_id
            snapshot = candidate_folder(folder_path(movie), io)
            self.assertEqual(snapshot.state, "complete")
            self.assertEqual(snapshot.entries[0].signature[2], ((1 << 96) | legacy_id).to_bytes(16, "little"))

    def test_zero_listed_size_uses_two_matching_handle_reads_for_nonempty_and_empty_files(self):
        tree = WindowsTree()
        root, movie, empty, art = (r"C:\Media", r"C:\Media\Beacon.mp4", r"C:\Media\Empty.mp4",
                                   r"C:\Media\poster.jpg")
        tree.nodes.update({root: metadata(2, directory=True),
                           movie: metadata(3, size=34, mtime=1797022585165611300),
                           empty: metadata(4), art: metadata(5, size=80)})
        tree.listed.update({movie: {"st_size": 0}, art: {"st_size": 0}})
        with tree.use() as io:
            snapshot = candidate_folder(folder_path(movie), io)
            self.assertEqual(snapshot.state, "complete")
            self.assertEqual({entry.name: entry.size for entry in snapshot.entries},
                             {"Beacon.mp4": 34, "Empty.mp4": 0, "poster.jpg": 80})
            for path in (movie, empty, art):
                self.assertEqual(tree.calls.count(("metadata", path)), 4)
            health = folder_health(folder_path(root), io)
            self.assertEqual((health["state"], health["art"][0][0], health["folders"][0][:2]),
                             ("complete", 80, (114, 80)))

    def test_zero_listed_size_stops_if_the_second_handle_stamp_changes(self):
        root, movie = r"C:\Media", r"C:\Media\Beacon.mp4"
        for size, field, changed in ((34, "st_size", 35), (0, "st_size", 1),
                                     (34, "st_ino", 9), (34, "st_mtime_ns", 19)):
            with self.subTest(size=size, field=field):
                tree = WindowsTree()
                tree.nodes.update({root: metadata(2, directory=True), movie: metadata(3, size=size)})
                tree.listed[movie] = {"st_size": 0}

                def read(path):
                    if path == movie and ("metadata", movie) in tree.calls:
                        tree.nodes[movie][field] = changed
                    return tree.read_metadata(path)

                with tree.use() as io, patch.object(windows_inspection, "_read_metadata", read):
                    snapshot = candidate_folder(folder_path(movie), io)
                    self.assertEqual((snapshot.state, snapshot.reason, snapshot.entries), ("partial", "changed", ()))
                    self.assertEqual(tree.calls.count(("metadata", movie)), 2)

    def test_positive_listed_size_and_zero_size_with_other_mismatches_still_stop(self):
        root, movie = r"C:\Media", r"C:\Media\Beacon.mp4"
        for listed in ({"st_size": 33}, {"st_size": 0, "st_mtime_ns": 19},
                       {"st_size": 0, "st_file_attributes": stat.FILE_ATTRIBUTE_READONLY}):
            with self.subTest(listed=listed):
                tree = WindowsTree()
                tree.nodes.update({root: metadata(2, directory=True), movie: metadata(3, size=34)})
                tree.listed[movie] = listed
                with tree.use() as io:
                    snapshot = candidate_folder(folder_path(movie), io)
                self.assertEqual((snapshot.state, snapshot.reason, snapshot.entries), ("partial", "changed", ()))
                self.assertEqual(tree.calls.count(("metadata", movie)), 1)

    def test_holding_can_confirm_a_conflict_but_aliases_keep_absence_unverified(self):
        tree = WindowsTree()
        media, holding = r"C:\Media", r"C:\Holding"
        leaf = holding + r"\Film.mkv"
        tree.nodes.update({media: metadata(2, directory=True), holding: metadata(3, directory=True)})
        candidate = folder_path(media + r"\Film.mkv")
        source, target = folder_path(media), folder_path(holding)
        with tree.use() as io:
            self.assertEqual(holding_preview(candidate, [(source, target)], (), io),
                             ("windows_alias", folder_path(leaf)))
            tree.nodes[leaf] = metadata(4, size=10)
            tree.listed[leaf] = {"st_size": 0}
            self.assertEqual(holding_preview(candidate, [(source, target)], (), io)[0], "conflict")
            self.assertEqual(holding_preview(candidate, [(source, source)], (), io)[0], "overlap")
            tree.nodes[holding]["st_ino"] = 2
            self.assertEqual(holding_preview(candidate, [(source, target)], (), io)[0], "overlap")
            tree.nodes[holding]["st_ino"] = 0
            self.assertEqual(holding_preview(candidate, [(source, target)], (), io)[0], "windows_identity")

    def test_holding_never_traverses_a_replaced_target_component(self):
        tree = WindowsTree()
        media, source = r"C:\Media", r"C:\Media\Films"
        target, child = r"C:\Holding", r"C:\Holding\Films"
        tree.nodes.update({media: metadata(2, directory=True), source: metadata(3, directory=True),
                           target: metadata(4, directory=True), child: metadata(5, directory=True)})
        def rename(path):
            if path == target and tree.calls.count(("scandir", target)) == 3:
                tree.nodes[child] = metadata(8, directory=True)
        tree.after_scan = rename
        with tree.use() as io:
            status, _ = holding_preview(folder_path(source + r"\Film.mkv"),
                                        [(folder_path(media), folder_path(target))], (), io)
        self.assertEqual(status, "changed")
        self.assertNotIn(("scandir", child), tree.calls)

    def test_cancellation_during_ancestor_checks_does_not_report_a_failure(self):
        tree = WindowsTree()
        root = r"C:\Media"
        tree.nodes[root] = metadata(2, directory=True)
        with tree.use() as io:
            result = folder_health(folder_path(root), io, cancelled=lambda: len(tree.calls) >= 2)
        self.assertEqual((result["state"], result["warnings"]), ("cancelled", []))
        self.assertNotIn(("scandir", root), tree.calls)
