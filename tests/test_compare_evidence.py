"""Exercise mixed library evidence, per-entry poster routing and unavailable selection."""
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from urllib.parse import quote

from file_views import ABSENT, AVAILABLE, MISSING, NONFILE, UNVERIFIED, compare_artwork, file_status, sidecar_poster
from matcher import classify
from quick_scan import read_movies
from tests.test_results_navigation import load_app


class CompareEvidence(unittest.TestCase):
    def test_selected_paths_distinguish_renamed_file_from_unreachable_parent(self):
        with tempfile.TemporaryDirectory() as tmp:
            parent = Path(tmp)
            old = parent / "Original title.mkv"
            new = parent / "Original title (2026).mkv"
            old.write_bytes(b"test")
            self.assertEqual(file_status(str(old)), UNVERIFIED)
            self.assertEqual(file_status(str(old), verify=True), AVAILABLE)
            old.rename(new)
            self.assertEqual(file_status(str(old), verify=True), MISSING)
            self.assertEqual(file_status(str(new), verify=True), AVAILABLE)
            self.assertEqual(file_status(str(parent / "missing source" / "Gone.mkv"), verify=True),
                             UNVERIFIED)
            self.assertEqual(file_status(str(parent), verify=True), NONFILE)
            alias = parent / "alias"
            alias.symlink_to(parent, target_is_directory=True)
            self.assertEqual(file_status(str(alias / new.name), verify=True), UNVERIFIED)

    def test_stream_and_remote_paths_are_never_automatically_probed(self):
        with patch("file_views.os.open", side_effect=AssertionError("unexpected probe")):
            for path, expected in ((None, ABSENT), ("", ABSENT),
                                   ("plugin://secret.invalid/", NONFILE),
                                   ("http://u:p@nas/Film.mkv?session=secret", NONFILE),
                                   ("smb://u:p@nas/Movies/Film.mkv", UNVERIFIED),
                                   ("nfs://nas/export/Film.mkv", UNVERIFIED),
                                   (r"\\nas\share\Film.mkv", UNVERIFIED)):
                with self.subTest(path=path):
                    self.assertEqual(file_status(path, verify=True), expected)

    def test_metadata_only_rows_remain_reviewable_without_a_physical_path_match(self):
        common = {"title": "Film", "year": 2026, "uniqueid": {"imdb": "tt123"}}
        rows = [dict(common, movieid=1), dict(common, movieid=2, file="plugin://media.invalid/stream/")]
        movies = read_movies(lambda *_: {"movies": rows, "limits": {"start": 0, "end": 2, "total": 2}})
        self.assertEqual([m["path"] for m in movies], ["", ""])
        self.assertEqual(classify(movies), {"same_path": [], "same_title_id": [(1, 2)], "title_year_hint": []})
        rows[1]["uniqueid"] = {}
        movies = read_movies(lambda *_: {"movies": rows, "limits": {"start": 0, "end": 2, "total": 2}})
        self.assertEqual(classify(movies)["title_year_hint"], [(1, 2)])

    def test_only_one_small_file_specific_poster_is_shown_from_folder_scan(self):
        with tempfile.TemporaryDirectory() as tmp:
            parent = Path(tmp)
            video = parent / "Film.mkv"
            video.write_bytes(b"fixture")
            (parent / "poster.jpg").write_bytes(b"generic")
            (parent / "Different-poster.jpg").write_bytes(b"unrelated")
            self.assertEqual(sidecar_poster(str(video)), "")
            poster = parent / "Film-poster.png"
            poster.write_bytes(b"cover")
            self.assertEqual(sidecar_poster(str(video)), str(poster))
            alternate = parent / "Film-poster.jpg"
            alternate.write_bytes(b"ambiguous")
            self.assertEqual(sidecar_poster(str(video)), "")
            alternate.unlink()
            poster.unlink()
            poster.symlink_to(parent / "poster.jpg")
            self.assertEqual(sidecar_poster(str(video)), "")
            self.assertEqual(sidecar_poster("smb://nas/share/Film.mkv"), "")

    def test_read_movies_keeps_poster_identity_outside_index_and_export(self):
        posters, requests = {}, []
        cover_a = "image://" + quote("/fixture/cover-a.jpg", safe="") + "/"
        cover_b = "/fixture/cover-b.jpg"
        def rpc(method, params):
            requests.append((method, params))
            return {"movies": [{"movieid": 17, "title": "Same", "art": {"poster": cover_a}},
                               {"movieid": 27, "title": "Same", "art": {"poster": cover_b}},
                               {"movieid": 41, "title": "Same", "art": {"fanart": cover_b}}],
                    "limits": {"start": 0, "end": 3, "total": 3}}
        movies = read_movies(rpc, review_art=posters)
        self.assertIn("art", requests[0][1]["properties"])
        self.assertEqual(posters, {17: (cover_a,), 27: (cover_b,)})
        self.assertFalse(any("art" in row for row in movies))
        for candidate in ("plugin://danger/thing", "image://smb%3A%2F%2Fu%3Ap%40nas%2Fcover.jpg/",
                          "https://img.test/cover.jpg?auth=private", "https://img.test/cover.jpg",
                          "image://" + quote("http://img.test/cover.jpg", safe="") + "/",
                          "smb://nas/media/poster.jpg", "nfs://nas/media/poster.jpg", "relative/poster.jpg",
                          "special://profile/%2e%2e/other.png", "file:///etc/passwd"):
            self.assertEqual(compare_artwork((candidate,), None, lambda path: path, lambda *_: ""), "")

    def test_quick_entrypoint_compares_stale_and_missing_metadata_without_offering_cleanup(self):
        app = load_app()
        app.tr = lambda key: {32191: "{} {}", 32091: "{} {} {}", 32072: "{}", 32094: "{}"}.get(key, str(key))
        app.xbmc.getInfoLabel = lambda key: "1920" if key.endswith("Width") else "1080"
        app.xbmcgui.DialogProgress = lambda: SimpleNamespace(create=lambda *_: None, iscanceled=lambda: False,
                                                             close=lambda: None)
        app.xbmcgui.ListItem = lambda **kwargs: kwargs
        app.D = SimpleNamespace(select=lambda *args, **kw: 0, ok=lambda *_: self.fail("compare blocked"))
        views, cleanup, read_only = [], [], []
        app.select_results = lambda *a, **kw: views.append(kw)
        app.show_match = lambda title, details: read_only.append(details)
        app.browse_report = lambda *args, **kw: args[4](kw.get("initial", 0))
        review = SimpleNamespace(cleanup=lambda raw, *a, **kw: cleanup.append(raw))
        with tempfile.TemporaryDirectory() as tmp:
            old, current = Path(tmp) / "Film.mkv", Path(tmp) / "Film (2026).mkv"
            old.write_bytes(b"test")
            old.rename(current)
            artwork = Path(tmp) / "existing.jpg"
            artwork.write_bytes(b"art fixture")
            common = {"title": "Film", "year": 2026, "uniqueid": {"tmdb": "7"}}
            rows = [dict(common, movieid=1, file=str(old), art={"poster": str(artwork)}),
                    dict(common, movieid=2, file=str(current), art={"poster": "/test/current.jpg"}),
                    dict(common, movieid=3)]
            app.rpc = lambda *_: {"movies": rows, "limits": {"start": 0, "end": 3, "total": 3}}
            def browse(title, entries, shortlist, **kwargs):
                self.assertEqual(len(entries), 3)
                app.compare_files(entries[2], entries, kwargs["evidence"],
                                  lambda key, view: view.with_size("Unknown", file_status(
                                      None if key[1] == 3 else str(old), verify=True)),
                                  kwargs["find_art"])
                for key, _ in entries:
                    kwargs["inspect"](key)
            app.browse_review = browse
            app.quick(review)
            self.assertEqual(cleanup, [str(current)])
            self.assertEqual(views[0]["statuses"], (f"{ABSENT} · 32364", str(MISSING)))
            self.assertEqual(views[0]["artwork"], ("", str(artwork)))
            self.assertIn(str(old), read_only[0])
            self.assertIn(str(MISSING), read_only[0])
            self.assertIn(str(ABSENT), read_only[1])
