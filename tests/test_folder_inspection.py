"""Exercise real temporary trees and mocked Kodi VFS without touching user media."""
import importlib.util
import json
from pathlib import Path
import stat
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from folder_inspection import (Entry, InspectionError, candidate_folder, entry_category,
                               folder_health, folder_path, holding_preview, stable_folder)
from full_scan import scan_files
from paths import display_path
from quick_scan import read_movies
from report_export import make_private_report, make_report
from review_ui import ReadOnlyReview


def adapter(vfs=None, show_hidden=True):
    src = Path(__file__).resolve().parents[1] / "kodi_io.py"
    spec = importlib.util.spec_from_file_location("_test_inspection_kodi_io", src)
    mod = importlib.util.module_from_spec(spec)
    with patch.dict("sys.modules", {"xbmcvfs": vfs or SimpleNamespace()}):
        spec.loader.exec_module(mod)
    return mod.KodiIO(lambda: show_hidden)


class VirtualVFS:
    def __init__(self, folders):
        self.folders = folders
        self.requests = []
        self.disconnect_after_list = False

    def exists(self, path):
        return any(path == parent or any(path == parent + name for name in names[1])
                   for parent, names in self.folders.items())

    def listdir(self, path):
        self.requests.append(path)
        response = self.folders[path]
        if self.disconnect_after_list:
            self.folders.clear()
        return response

    def Stat(self, path):
        if not self.exists(path):
            raise RuntimeError("fixture secret should never surface")
        return SimpleNamespace(st_size=lambda: 40, st_ctime=lambda: 1, st_mtime=lambda: 1,
                               st_mode=lambda: (stat.S_IFDIR if path.endswith("/") else stat.S_IFREG) | 0o755)


class LocalInspection(unittest.TestCase):
    def test_candidate_inventory_categories_and_real_empty(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            for name in ("Movie.mkv", "Movie.en.srt", "Movie.nfo", "poster.png",
                         "Movie-trailer.mkv", "Other.mp4", "notes.txt"):
                (root / name).write_bytes(b"fixture")
            (root / "subfolder").mkdir()
            (root / "extras").mkdir()
            io = adapter()
            snapshot = candidate_folder(folder_path(str(root / "Movie.mkv")), io)
            self.assertEqual(snapshot.state, "complete")
            self.assertEqual({entry_category(e) for e in snapshot.entries},
                             {"subtitles", "nfo", "art", "extras", "videos", "unknown", "directories", "extra_dirs"})
            self.assertEqual(stable_folder(folder_path(str(root / "subfolder")), io, 5).state, "complete")
            missing = candidate_folder(folder_path(str(root / "subfolder" / "Movie.mkv")), io)
            self.assertEqual((missing.state, missing.reason, missing.entries), ("partial", "candidate", ()))
            self.assertEqual(stable_folder(folder_path(str(root / "missing")), io, 5).state, "unverified")
            bounded = stable_folder(folder_path(temp), io, 2)
            self.assertEqual((bounded.state, bounded.reason, len(bounded.entries)), ("truncated", "limit", 2))

    def test_no_follow_in_local_ancestor_or_entry(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "real").mkdir()
            (root / "real" / "child").mkdir()
            (root / "alias").symlink_to("real", target_is_directory=True)
            io = adapter()
            linked = stable_folder(folder_path(str(root / "alias" / "child")), io, 10)
            self.assertEqual(linked.state, "unverified")
            local = stable_folder(folder_path(temp), io, 10)
            self.assertEqual((local.state, local.reason), ("partial", "unsafe"))

    def test_repeated_listing_detects_changed_entries_and_disappearance(self):
        base = folder_path("/media")
        entry = Entry("film.mkv", "film.mkv", "file", (16, 1))
        changed = Entry("film.mkv", "film.mkv", "file", (16, 2))
        for other, reason in ((((), (changed,), ""), "changed"), (OSError("fixture secret"), "unavailable")):
            with self.subTest(reason=reason):
                replies = iter([((), (entry,), ""), other])
                def inspect(*_):
                    result = next(replies)
                    if isinstance(result, Exception):
                        raise result
                    return result
                snap = stable_folder(base, SimpleNamespace(inspect=inspect), 10)
                self.assertEqual((snap.state, snap.reason, snap.entries), ("partial", reason, (entry,)))

    def test_health_uses_logical_sizes_and_conservative_hints_only_on_full_coverage(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            folder = root / "Pictures"
            folder.mkdir()
            for name, size in (("Sample Movie.mkv", 12), ("Sample Movie.en.srt", 3),
                               ("Sample Movie-poster.png", 500), ("poster.jpg", 150),
                               ("Different Title.nfo", 4), ("Sample Movie.extended.nfo", 10)):
                (folder / name).write_bytes(b"x" * size)
            before = {p: (p.stat().st_mtime_ns, p.read_bytes()) for p in folder.iterdir()}
            progress = []
            io = adapter()
            result = folder_health(folder_path(temp), io, update=lambda *a: progress.append(a), hints=True)
            self.assertEqual((result["state"], result["counts"]), ("complete", (2, 2)))
            self.assertEqual([size for size, _ in result["art"]], [500, 150])
            self.assertEqual(result["folders"][0][:2], (679, 650))
            self.assertTrue(result["sidecars"]["likely"][0][1].endswith("Different Title.nfo"))
            self.assertEqual([Path(p).name for _, p in result["sidecars"]["uncertain"]], ["poster.jpg"])
            self.assertEqual(len(progress), 2)
            bounded = folder_health(folder_path(temp), io, max_entries=3, hints=True)
            self.assertEqual((bounded["state"], bounded["sidecars"]["likely"]), ("truncated", []))
            depth = folder_health(folder_path(temp), io, max_depth=0, hints=True)
            self.assertEqual(depth["warnings"][0][1], "depth")
            cancelled = folder_health(folder_path(temp), io, cancelled=lambda: True, hints=True)
            self.assertEqual(cancelled["state"], "cancelled")
            self.assertEqual(before, {p: (p.stat().st_mtime_ns, p.read_bytes()) for p in folder.iterdir()})


class NetworkInspection(unittest.TestCase):
    def test_filtered_vfs_inventory_is_partial_but_health_counts_observed_sizes(self):
        root = "smb://nas/Videos/"
        io = adapter(VirtualVFS({root: ([], ["Movie.mkv", "poster.jpg"])}), show_hidden=False)
        snapshot = candidate_folder(folder_path(root + "Movie.mkv"), io)
        self.assertEqual((snapshot.state, snapshot.reason), ("partial", "visibility"))
        health = folder_health(folder_path(root), io)
        self.assertEqual((health["state"], health["art"][0][0]), ("partial", 40))

    def test_vfs_empty_disconnect_and_nonempty_are_distinct(self):
        for root in ("smb://domain;user:fixture-secret@nas/Videos/", "nfs://nas/export/"):
            with self.subTest(root=display_path(root)):
                path = folder_path(root + "Movie.mkv")
                vfs = VirtualVFS({root: ([], ["Movie.mkv", "Movie.en.srt"])})
                self.assertEqual(candidate_folder(path, adapter(vfs)).state, "complete")
                self.assertEqual(vfs.requests, [root, root])
                health = folder_health(folder_path(root), adapter(vfs), hints=True)
                self.assertEqual(health["sidecars"], {"likely": [], "uncertain": []})
                self.assertNotIn("fixture-secret", repr(health))
                vfs.folders[root] = ([], [])
                empty = candidate_folder(path, adapter(vfs))
                self.assertEqual((empty.state, empty.reason), ("unverified", "empty_network"))
                vfs.folders[root] = ([], ["Movie.mkv"])
                vfs.disconnect_after_list = True
                lost = candidate_folder(path, adapter(vfs))
                self.assertEqual((lost.state, lost.reason), ("unverified", "unavailable"))

    def test_vfs_rejects_ambiguous_encoded_unsafe_and_oversized_listings(self):
        root = "smb://nas/Videos/"
        for names, limit, state, reason in (
                (["a.mkv", "A.MKV"], 5, "partial", "ambiguous"),
                (["%252e%252e"], 5, "unverified", "unsafe"),
                (["one.png", "two.png"], 1, "truncated", "limit")):
            with self.subTest(reason=reason):
                vfs = VirtualVFS({root: ([], names)})
                result = stable_folder(folder_path(root), adapter(vfs), limit)
                self.assertEqual((result.state, result.reason), (state, reason))

    def test_holding_remote_readable_conflict_and_unverified_empty(self):
        for prefix in ("smb://u:p@host/", "nfs://host/"):
            candidate = folder_path(prefix + "Media/Drama/Film.mkv")
            source = folder_path(prefix + "Media")
            target = folder_path(prefix + "Holding")
            base = prefix + "Holding/"
            vfs = VirtualVFS({base: (["Drama"], []), base + "Drama/": ([], ["Film.mkv"])})
            for files, expected in ((["Film.mkv"], "conflict"), (["sibling.txt"], "not_listed"), ([], "unknown")):
                vfs.folders[base + "Drama/"] = ([], files)
                status, dest = holding_preview(candidate, [(source, target)], [], adapter(vfs))
                self.assertEqual((status, dest.parts), (expected, ("Holding", "Drama", "Film.mkv")))
                self.assertNotIn("u:p", display_path(dest.path))


class HoldingInspection(unittest.TestCase):
    def test_longest_root_conflict_overlap_unknown_and_no_creation(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            for name in ("Movies/Drama", "MoviesOld", "Holding/Drama", "Other"):
                (root / name).mkdir(parents=True)
            candidate = folder_path(str(root / "Movies/Drama/Film.mkv"))
            place = lambda name: folder_path(str(root / name))
            broad = (place("Movies"), place("Holding"))
            specific = (place("Movies/Drama"), place("Other"))
            io = adapter()
            status, target = holding_preview(candidate, [broad, specific], [], io)
            self.assertEqual((status, target.path), ("not_listed", str(root / "Other/Film.mkv")))
            self.assertEqual(list((root / "Other").iterdir()), [])
            (root / "Holding/Drama/Film.mkv").write_bytes(b"test")
            status, target = holding_preview(candidate, [broad], [], io)
            self.assertEqual((status, target.path), ("conflict", str(root / "Holding/Drama/Film.mkv")))
            self.assertEqual((root / "Holding/Drama/Film.mkv").read_bytes(), b"test")
            self.assertEqual(holding_preview(candidate, [(broad[0], place("Movies/Drama"))], [], io)[0], "overlap")
            self.assertEqual(holding_preview(candidate, [(broad[0], place("MoviesOld"))], [str(root / "MoviesOld")], io)[0], "overlap")
            self.assertEqual(holding_preview(candidate, [broad], [None], io)[0], "conflict")
            self.assertEqual(holding_preview(candidate, [specific], [None], io)[0], "unknown")
            self.assertEqual(holding_preview(candidate, [specific], [str(root / "Missing")], io)[0], "unknown")
            self.assertEqual(holding_preview(candidate, [(broad[0], place("Missing"))], [], io)[0], "unknown")
            self.assertEqual(holding_preview(candidate, [(place("MoviesOld"), place("Other"))], [], io)[0], "unmapped")
            self.assertEqual(holding_preview(candidate, [broad, broad], [], io)[0], "ambiguous")

    def test_refuses_unsafe_components_and_compares_smb_without_account(self):
        for path in ("smb://host/share/a%2fb", "/media/../target", "nfs://host/share/a?query=secret",
                     "special://home/media", "smb://host/share/a%250A"):
            with self.subTest(path=path), self.assertRaises(InspectionError):
                folder_path(path)
        a = folder_path("smb://one:pass@NAS:445/Films/Movie.mkv")
        b = folder_path("smb://two:pass@nas/films")
        self.assertEqual(a.relative_to(b), ("Movie.mkv",))
        self.assertIsNone(a.relative_to(folder_path("smb://nas/FilmsOld")))
        unc = folder_path(r"\\NAS\Films\Classics\Movie.mkv")
        self.assertEqual(unc.relative_to(folder_path(r"\\nas\films")), ("Classics", "Movie.mkv"))


class ReviewPrivacy(unittest.TestCase):
    def test_raw_paths_separate_from_public_and_private_duplicate_reports(self):
        from tests.test_full_scan import VirtualIO

        raw = "smb://user:fixture-secret@nas/Movies/Film.mkv"
        other = "nfs://nas/Movies/Copy.mkv"
        io = VirtualIO({raw: b"same", other: b"same"})
        paths = {}
        result = scan_files(["root"], io, review_paths=paths)
        self.assertEqual(paths[display_path(raw)], raw)
        private = make_private_report("full", result, roots=[raw])
        public = make_report("full", result, sources=("smb", "nfs"))
        self.assertIn("smb://nas/Movies/Film.mkv", private)
        self.assertNotIn("fixture-secret", private + public + json.dumps(result))
        self.assertNotIn("Film.mkv", public)
        masked = {}
        scan_files(["root"], VirtualIO({raw: b"a", raw.replace("user:fixture-secret", "other:x"): b"b"}),
                   review_paths=masked)
        self.assertIsNone(masked[display_path(raw)])

        def rpc(*_):
            return {"movies": [{"movieid": 1, "file": raw}], "limits": {"start": 0, "end": 1, "total": 1}}
        movie_paths = {}
        movies = read_movies(rpc, review_paths=movie_paths)
        self.assertEqual(movie_paths, {1: raw})
        self.assertNotIn("fixture-secret", json.dumps(movies))

    def test_nearby_files_work_before_reference_and_reference_can_be_cleared(self):
        raw = "smb://fixture:secret@nas/Movie/Film.mkv"
        other = "nfs://nas/Archive/Copy.mkv"
        views, choosers, inspected = [], [], []
        actions = iter([("row", 0, 100), ("reference", 0, 201), ("reference", 0, 201),
                        ("reference", 0, 201), None])
        choices = iter([1, -1, 0])
        D = SimpleNamespace(select=lambda title, labels, preselect: choosers.append((labels, preselect)) or next(choices),
                            textviewer=lambda title, text, **kw: inspected.append(text))
        def show(title, summary, rows, buttons, **kwargs):
            views.append((rows, buttons, kwargs["focus"]))
            if len(views) <= 2:
                self.assertFalse(choosers)
            return next(actions)
        progress = lambda: SimpleNamespace(create=lambda *_: None, iscanceled=lambda: False, close=lambda: None)
        vfs = VirtualVFS({"smb://fixture:secret@nas/Movie/": ([], ["Film.mkv", "Film.nfo"])})
        ui = ReadOnlyReview(D, lambda n: "{}", show, progress, adapter(vfs), lambda: ())
        ui.cleanup(raw, display_path(raw), 32187, 1, lambda _: (other, display_path(other)))
        self.assertEqual(choosers, [(["{}", other], 0), (["{}", other], 1), (["{}", other], 1)])
        self.assertEqual(len(views[0][0]), 1)
        self.assertEqual([other in view[0][0][1] for view in views], [False, False, True, True, False])
        self.assertEqual([action for _, action in views[0][1]], ["inventory", "reference", "actions"])
        self.assertEqual([view[2] for view in views], [100, 100, 201, 201, 201])
        self.assertEqual(len(inspected), 1)
        self.assertEqual(len(vfs.requests), 2)
        self.assertNotIn("secret", repr((views, choosers, inspected)))

    def test_holding_preview_stops_after_source_changes_during_check(self):
        raw = "nfs://nas/Movies/Film.mkv"
        base = "nfs://nas/Movies/"
        target = "nfs://nas/Holding/"
        vfs = VirtualVFS({base: ([], ["Film.mkv"]), target: ([], ["other.txt"])})
        inspected = []
        D = SimpleNamespace()
        actions = iter([("actions", 0, 201), ("row", 1, 100), ("back", 0, 202), None, None])
        progress = lambda: SimpleNamespace(create=lambda *_: None, iscanceled=lambda: False, close=lambda: None)

        def read_sources():
            del vfs.folders[base]  # Interrupt the source after it has passed initial verification.
            return ()

        def select(title, subtitle, rows, buttons, **kwargs):
            if title == "32237":
                inspected.append(rows[0][1])
            return next(actions)

        ui = ReadOnlyReview(D, lambda n: str(n) + (" {}" if n == 32264 else ""),
                            select, progress, adapter(vfs), read_sources)
        ui.mappings.append((folder_path(base), folder_path(target)))
        ui.cleanup(raw, raw, 32187, 0, lambda _: None)
        self.assertEqual(len(inspected), 1)
        self.assertIn("32162", inspected[0])
        self.assertIn("nfs://nas/Holding/Film.mkv", inspected[0])

    def test_holding_surfaces_inside_move_and_rechecks_a_changed_mapping(self):
        base, target = "nfs://nas/Movies/", "nfs://nas/Holding/"
        raw = base + "Film.mkv"
        vfs = VirtualVFS({base: ([], ["Film.mkv"]), target: ([], ["Film.mkv"])})
        actions = iter([("actions", 0, 201), ("row", 1, 100), ("setup", 0, 202),
                        ("back", 0, 202), None, None])
        views = []
        choices = iter([0, -1])
        D = SimpleNamespace(select=lambda *args, **kwargs: next(choices))
        progress = lambda: SimpleNamespace(create=lambda *_: None, iscanceled=lambda: False, close=lambda: None)

        def select(title, subtitle, rows, buttons, **kwargs):
            if title == "32237":
                views.append((rows[0][1], [action for _, action in buttons]))
            return next(actions)

        ui = ReadOnlyReview(D, lambda n: str(n) + (" {}" if n == 32264 else ""),
                            select, progress, adapter(vfs), lambda: ())

        def add_mapping():
            ui.mappings.append((folder_path(base), folder_path(target)))
            return True

        with patch.object(ui, "_add_mapping", side_effect=add_mapping) as configure:
            ui.cleanup(raw, raw, 32187, 0, lambda _: None)
        configure.assert_called_once()
        self.assertEqual(len(views), 2)
        self.assertIn("setup", views[0][1])
        self.assertIn("setup", views[1][1])
        self.assertIn("32160", views[1][0])
        self.assertIn("nfs://nas/Holding/Film.mkv", views[1][0])
