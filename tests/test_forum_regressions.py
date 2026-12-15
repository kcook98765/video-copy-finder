"""Synthetic reproductions of the reported cases through Kodi-facing adapters."""
import json
import stat
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
from urllib.parse import quote
from xml.etree import ElementTree

from folder_inspection import entry_category, folder_health, folder_path
from health_artwork import Preview
from report_export import make_report
from full_scan import scan_files
from matcher import classify
from quick_scan import read_movies
from tests.test_folder_inspection import VirtualVFS, adapter
from tests.test_full_scan_entry import SOURCE, kodi_app, snapshot


ROASTS = (
    "Dean Martin Celebrity Roast ~ George Washington (1974).avi",
    "DeanMartinCelebrityRoasts-BobHope.avi",
)


def library_rows(paths):
    rows = [{"movieid": n, "file": path, "title": "Dean Martin Celebrity Roast", "year": 1974}
            for n, path in enumerate(paths, 1)]
    return read_movies(lambda *_: {"movies": rows,
                                   "limits": {"start": 0, "end": len(rows), "total": len(rows)}})


class ForumRegressions(unittest.TestCase):
    def test_kodi_title_year_does_not_merge_different_qualifiers(self):
        for name in (ROASTS[1], ROASTS[1][:-4] + ".mkv"):
            with self.subTest(name=name):
                movies = library_rows(["/Roasts/" + ROASTS[0], "/Roasts/" + name])
                self.assertEqual(classify(movies)["title_year_hint"], [])

    def test_selected_folder_names_alone_do_not_merge_roasts_but_exact_bytes_do(self):
        with tempfile.TemporaryDirectory() as temp:
            first, second = (Path(temp) / name for name in ROASTS)
            first.write_bytes(b"one")
            second.write_bytes(b"two")
            self.assertEqual(scan_files([temp], adapter())["possible"], [])
            second.write_bytes(b"one")
            self.assertEqual(len(scan_files([temp], adapter())["groups"]), 1)

    def test_nested_artwork_role_totals(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for directory in (root, root / "One Movie", root / "Two Movies"):
                directory.mkdir(exist_ok=True)
                (directory / "poster.jpg").write_bytes(b"poster")
                (directory / "fanart.jpg").write_bytes(b"fanart")
            result = folder_health(folder_path(temp), adapter())
            self.assertEqual(result["counts"], (6, 3))
            self.assertEqual(result["roles"]["poster"], 3)
            self.assertEqual(result["roles"]["fanart"], 3)

    def test_selected_folder_allows_iso_and_ignores_archives_without_size_only_exact(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for name, data in {
                "Some Film.iso": b"one", "Some Film (1974).iso": b"two",
                "Some Film.rar": b"one", "Some Film.zip": b"two", "Some Film.7z": b"two",
            }.items():
                (root / name).write_bytes(data)
            result = scan_files([temp], adapter())
            self.assertEqual(result["found"], 2)
            self.assertEqual(len(result["possible"]), 1)
            self.assertEqual(result["groups"], [])


    def test_weak_matches_keep_normalized_copies_and_separate_episodes_and_extras(self):
        movies = library_rows([
            "/A/Dean Martin Celebrity Roast - Bob Hope (1974).avi",
            "/B/Dean.Martin.Celebrity.Roast.Bob.Hope.1080p.mkv",
            "/B/Dean Martin Celebrity Roast - Bob Hope - S01E02.avi",
            "/A/Dean Martin Celebrity Roast - Bob Hope - S01E03.avi",
            "/B/Extras/Dean.Martin.Celebrity.Roast.Bob.Hope.mkv",
            "/A/Dean Martin Celebrity Roast - Bob Hope-trailer.mkv",
            "/B/Dean Martin Celebrity Roast - Bob Hope-trailer (1974).avi",
        ])
        self.assertEqual(classify(movies)["title_year_hint"], [(1, 2), (6, 7)])

    def test_large_health_inventory_root_only_recursive_and_capped(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "poster.jpg").write_bytes(b"123")
            for number in range(314):
                child = root / f"Movie {number:03}"
                child.mkdir()
                for name in ("poster.jpg", "Movie-fanart.png", "Movie.mkv"):
                    (child / name).write_bytes(b"sample")
            io = adapter()
            recursive = folder_health(folder_path(temp), io)
            self.assertEqual(recursive["scan_counts"][:2], (315, 315))
            self.assertEqual(recursive["state"], "complete")
            self.assertEqual(recursive["roles"], {"poster": 315, "fanart": 314})
            self.assertEqual(len(recursive["art"]), 20)
            self.assertEqual(len(recursive["art_rows"]), 629)
            self.assertEqual(recursive["folder_rows"][-1].media, 1)
            shallow = folder_health(folder_path(temp), io, recursive=False)
            self.assertEqual(shallow["scan_counts"][:2], (1, 1))
            self.assertEqual(shallow["state"], "complete")
            self.assertEqual(shallow["roles"], {"poster": 1})
            limited = folder_health(folder_path(temp), io, max_entries=325)
            self.assertEqual(limited["state"], "truncated")
            self.assertLess(len(limited["art_rows"]), 629)
            self.assertEqual(limited["scan_counts"][2], 325)

    def test_folder_health_counts_legacy_tbn_separately_without_preview_or_sidecar_hints(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            child = root / "Private Child"
            child.mkdir()
            (root / "poster.jpg").write_bytes(b"jpg")
            (root / "fanart.png").write_bytes(b"png")
            (child / "Private Movie.tbn").write_bytes(b"legacy")
            (child / "Private Fanart.TBN").write_bytes(b"legacy")
            io = adapter()
            result = folder_health(folder_path(temp), io, hints=True)
            self.assertEqual(result["state"], "complete")
            self.assertEqual(result["counts"], (4, 2))
            self.assertEqual(result["root_art_size"], 18)
            self.assertEqual(result["roles"], {"poster": 1, "fanart": 1, "legacy_tbn": 2})
            self.assertEqual(result["folder_rows"][1].roles, {"legacy_tbn": 2})
            self.assertFalse(any(path.casefold().endswith(".tbn")
                                 for rows in result["sidecars"].values() for _, path in rows))
            self.assertEqual(entry_category(SimpleNamespace(name="poster.tbn", kind="file")), "unknown")
            self.assertEqual(folder_health(folder_path(temp), io, recursive=False)["counts"], (2, 1))
            mock = Mock()
            preview = Preview(mock)
            try:
                for row in result["art_rows"]:
                    if row.name.casefold().endswith(".tbn"):
                        self.assertIsNone(preview.load(row))
                mock.read_health_artwork.assert_not_called()
            finally:
                preview.close()
            report = make_report("health", result, sources=["local"])
            self.assertIn("Artwork observed: 4", report)
            self.assertIn("Legacy TBN: 2", report)
            self.assertNotIn("Private", report)
            self.assertNotIn(temp, report)

    def test_health_network_children_keep_vfs_spelling_and_unavailable_status(self):
        for root in ("smb://u:p@nas/Films/", "nfs://nas/Films/"):
            with self.subTest(root=root):
                vfs = VirtualVFS({
                    root: (["A%20Film", "Z"], ["poster.jpg"]),
                    root + "A%20Film/": ([], ["fanart.jpg", "thumb.jpg"]),
                    root + "Z/": ([], []),
                })
                result = folder_health(folder_path(root), adapter(vfs))
                self.assertEqual(result["state"], "partial")
                self.assertEqual(result["roles"], {"poster": 1, "fanart": 1, "thumb": 1})
                self.assertIn(root + "A%20Film/", vfs.requests)
                self.assertTrue(any(row.reason == "empty_network" for row in result["folder_rows"]))
                self.assertTrue(all("u:p@" not in row.label for row in result["folder_rows"]))

    def test_unverified_network_child_can_leave_only_two_root_artworks(self):
        root = "nfs://nas/Movies/"
        vfs = VirtualVFS({
            root: (["Child"], ["poster.jpg", "fanart.jpg"]),
            root + "Child/": ([], []),
        })
        result = folder_health(folder_path(root), adapter(vfs))
        self.assertEqual(result["state"], "partial")
        self.assertEqual({row.name for row in result["art_rows"]}, {"poster.jpg", "fanart.jpg"})
        self.assertEqual(result["warnings"], [(root + "Child", "empty_network")])
        self.assertIn(root + "Child/", vfs.requests)


    def test_health_outside_local_symlink_is_never_traversed(self):
        with tempfile.TemporaryDirectory() as temp:
            root, neighbor = Path(temp) / "Movies", Path(temp) / "Neighbor"
            root.mkdir()
            neighbor.mkdir()
            (neighbor / "poster.jpg").write_bytes(b"outside")
            (root / "Link").symlink_to(neighbor, target_is_directory=True)
            result = folder_health(folder_path(str(root)), adapter())
            self.assertEqual(result["state"], "partial")
            self.assertFalse(result["art_rows"])
            self.assertEqual(result["warnings"][0][1], "unsafe")


class ForumMenuTests(unittest.TestCase):
    def test_library_menu_compare_resolves_iso_smb_art_and_size_only_on_open(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            iso, thumb, cache = (root / name for name in ("Film.iso", "thumb.jpg", "a1234567.png"))
            for path in (iso, thumb, cache):
                path.write_bytes(b"123456")
            remote = "smb://user:private@nas/Films/Film.mkv"
            url = "https://images.invalid/poster.png"
            wrapped = f"image://{quote(url, safe='')}/"
            rows = [
                {"file": str(iso), "art": {"poster": str(root / "missing.jpg")},
                 "thumbnail": str(thumb)},
                {"file": remote, "art": {"poster": wrapped}},
                {"file": "/elsewhere/Film.rar"},
            ]
            for number, row in enumerate(rows):
                row.update(movieid=number, title="Film", year=1974, uniqueid={"tmdb": "7"})

            def vfs_stat(path):
                sizes = {str(iso): 6, remote: 8700}
                return SimpleNamespace(st_mode=lambda: stat.S_IFREG, st_size=lambda: sizes[path])

            def rpc(request):
                query = json.loads(request)
                if query["method"] == "Textures.GetTextures":
                    result = {"textures": [{"url": wrapped, "cachedurl": "a/a1234567.png"}]}
                else:
                    self.assertEqual(query["method"], "VideoLibrary.GetMovies")
                    result = {"movies": rows, "limits": {"start": 0, "end": 3, "total": 3}}
                return json.dumps({"result": result})

            # Matrix and later builds accept the same label/label2 constructor.
            def list_item(label, label2="", path="", offscreen=False):
                return SimpleNamespace(label=label, label2=label2)

            progress, dialog = Mock(), Mock()
            progress.iscanceled.return_value = False
            dialog.select.return_value = 0
            vfs = SimpleNamespace(Stat=Mock(side_effect=vfs_stat),
                                  translatePath=Mock(return_value=str(cache)),
                                  File=Mock(side_effect=AssertionError("Compare opened media")))
            answers = iter([("row", 0, 100), ("row", 1, 100), ("row", 0, 100),
                            ("compare", 0, 200), None, None, None, None, None])
            views = []
            with kodi_app(dialog, progress, vfs) as app:
                app.xbmcgui.ListItem = list_item
                app.xbmc.executeJSONRPC = rpc
                app.xbmc.getInfoLabel = lambda name: "1920" if name.endswith("Width") else "1080"

                def select(*args, **kwargs):
                    if kwargs.get("columns"):
                        views.append(kwargs)
                    elif not views:
                        vfs.Stat.assert_not_called()
                    return next(answers)

                app.select_results = select
                app.main()
            self.assertEqual([call.args[0] for call in vfs.Stat.call_args_list], [str(iso), remote])
            self.assertIn("6 bytes", views[0]["columns"][0][3])
            self.assertIn("8700", views[0]["columns"][1][3].replace(",", ""))
            self.assertEqual(views[0]["artwork"], (str(thumb), str(cache)))
            self.assertTrue(all("private@" not in str(column) for column in views[0]["columns"]))
            vfs.File.assert_not_called()

    def test_filesystem_compare_art_uses_exact_kodi_path_or_local_sidecar(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            media = root / "Media"
            media.mkdir()
            a, b = media / "Chosen Film.mkv", media / "Copy.mkv"
            left, right = root / "chosen.jpg", media / "Copy-thumb.png"
            for path in (a, b, left, right):
                path.write_bytes(b"fixture")
            before = snapshot(root)
            dialog, progress = Mock(), Mock()
            dialog.select.side_effect = [0, 0, 0]
            dialog.browseSingle.return_value = str(media)
            progress.iscanceled.return_value = False
            responses = iter([
                {"movies": [{"file": "/Wrong/Chosen Film.mkv", "art": {"poster": str(right)}},
                            {"file": str(a), "art": {"poster": str(left)}}],
                 "limits": {"start": 0, "end": 2, "total": 2}},
                {"movies": [{"file": "/Wrong/Copy.mkv", "art": {"poster": str(left)}}],
                 "limits": {"start": 0, "end": 1, "total": 1}},
            ])
            with kodi_app(dialog, progress, SimpleNamespace()) as app:
                app.xbmc.getInfoLabel = lambda _: "1920"
                app.rpc = Mock(side_effect=lambda *_: next(responses))
                app.choose_roots = lambda: [str(media)]
                app.select_results = Mock(side_effect=[
                    ("row", 1, 100), ("row", 0, 100), ("row", 0, 100),
                    ("compare", 0, 200), None, None, None, None, None,
                ])
                app.main()
                view, = [call.kwargs for call in app.select_results.call_args_list if call.kwargs.get("columns")]
                self.assertEqual(view["artwork"], (str(left), str(right)))
                self.assertIn("matching file bytes", view["evidence"])
                self.assertEqual(len(app.rpc.call_args_list), 2)
            self.assertEqual(snapshot(root), before)


    def test_size_reasons_and_narrow_matrix_compare_remain_reviewable(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "directory.iso").mkdir()
            iso = root / "Film.iso"
            iso.write_bytes(b"")
            dialog, progress = Mock(), Mock()
            vfs = SimpleNamespace(Stat=Mock(return_value=SimpleNamespace(
                st_mode=lambda: stat.S_IFREG, st_size=lambda: 0)))
            with kodi_app(dialog, progress, vfs) as app:
                files = (
                    (None, "Kodi has no path"),
                    (str(root / "directory.iso"), "Directory or non-file"),
                    (str(root / "Gone.mkv"), "File not found"),
                    (str(root / "Film.zip"), "Unsupported archive type (.zip)"),
                    (str(root / "Film.rar"), "Unsupported archive type (.rar)"),
                    (str(root / "Film.7z"), "Unsupported archive type (.7z)"),
                    ("rar://archive/Film.mkv", "Archive member or listing"),
                    (str(root / "Film.strm"), "Unsupported media extension (.strm)"),
                    ("plugin://video/example", "Directory or non-file"),
                )
                movie = {"title": "Film"}
                for raw, label in files:
                    with self.subTest(raw=raw):
                        self.assertIn(label, app.compared_movie_file(raw, app.movie_file(movie, raw)).fields[0][1])
                vfs.Stat.assert_not_called()
                self.assertEqual(app.compared_movie_file(str(iso), app.movie_file(movie, str(iso))).fields[0][1], "0 bytes")
                vfs.Stat.side_effect = RuntimeError("private path")
                self.assertIn("stale or inaccessible", app.compared_movie_file(
                    "nfs://nas/Films/Gone.iso", app.movie_file(movie, None)).fields[0][1])
                app.xbmc.getInfoLabel = lambda key: "720"
                first = (("movie", 1), app.movie_file(movie, str(iso)))
                second = (("movie", 2), app.movie_file(movie, None))
                app.compare_files(first, [first, second], "Metadata only",
                                  refresh=lambda key, view: app.compared_movie_file(
                                      str(iso) if key[1] == 1 else None, view),
                                  find_art=Mock(side_effect=AssertionError("Narrow view loaded art")))
                self.assertIn("Metadata only", dialog.textviewer.call_args.args[1])
                self.assertIn("Kodi has no path", dialog.textviewer.call_args.args[1])

    def test_health_menu_export_writes_redacted_complete_partial_and_cancelled(self):
        class HealthDialog:
            def __init__(self, *args):
                self.controls = {}

            def getControl(self, key):
                return self.controls.setdefault(key, Mock(getSelectedPosition=lambda: -1))

            def setFocusId(self, key):
                self.focus = key

            def doModal(self):
                self.onInit()
                self.getControl(206).setLabel.assert_called_once_with("Export report")
                if not self.rows:
                    self.assert_empty_focus()
                self.onClick(206)

            def assert_empty_focus(self):
                if self.focus != 206:
                    raise AssertionError("Export should be focused when the result has no artwork")

        skin = ElementTree.parse(SOURCE / "resources/skins/Default/1080i/VideoCopyFinderHealth.xml")
        export = skin.find(".//control[@id='206']")
        self.assertEqual(export.attrib["type"], "button")
        self.assertEqual(skin.find(".//control[@id='205']/onright").text, "206")
        for state, scope in (("complete", 0), ("complete", 1), ("partial", 0), ("cancelled", 0)):
            with self.subTest(state=state, scope=scope), tempfile.TemporaryDirectory() as temp:
                root, output = Path(temp) / "Private Movies", Path(temp) / "Exports"
                root.mkdir()
                output.mkdir()
                if state == "partial":
                    unrelated = Path(temp) / "Neighbor"
                    unrelated.mkdir()
                    (root / "private link").symlink_to(unrelated, target_is_directory=True)
                if scope == 1:
                    (root / "Child").mkdir()
                    (root / "Child" / "poster.jpg").write_bytes(b"excluded")
                before = snapshot(root)
                dialog, progress = Mock(), Mock()
                dialog.select.side_effect = [0, 0, scope, -1]
                dialog.browseSingle.side_effect = [str(root), str(output)]
                dialog.yesno.side_effect = [False, True]
                progress.iscanceled.return_value = state == "cancelled"
                with kodi_app(dialog, progress, SimpleNamespace()) as app:
                    app.xbmcgui.WindowXMLDialog = HealthDialog
                    app.xbmc.getInfoLabel = lambda _: "19.5"
                    app.select_results = Mock(side_effect=[("row", 2, 100), None])
                    with patch.dict(sys.modules) as modules:
                        modules.pop("health_window", None)
                        app.main()
                report, = output.iterdir()
                self.assertTrue(report.name.startswith("video-copy-finder-report-"))
                body = report.read_text(encoding="ascii")
                self.assertIn(f"Status: {state.capitalize()}", body)
                expected = "Selected folder only" if scope else "Selected folder and subfolders"
                self.assertIn(f"Scope: {expected}", body)
                self.assertIn("Poster: 0", body)
                self.assertNotIn(str(root), body)
                self.assertNotIn("private link", body)
                self.assertEqual(snapshot(root), before)
