"""Exercise report paging and browser return state without a Kodi process."""
import importlib.util
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from file_views import make_file_view


def entry(key, path, size="102 B"):
    return (key, make_file_view(path, path, "", ((32218, size),), "Unknown"))


def load_app():
    src = Path(__file__).resolve().parents[1] / "default.py"
    templates = {32063: "Page {} of {}", 32081: "Start {}", 32082: "Remove {}"}
    addon = SimpleNamespace(getLocalizedString=lambda n: templates.get(n, str(n)),
                            getAddonInfo=lambda _: "synthetic")
    spec = importlib.util.spec_from_file_location("_test_vcf_default", src)
    app = importlib.util.module_from_spec(spec)
    with patch.dict("sys.modules", {
        "xbmc": SimpleNamespace(), "xbmcaddon": SimpleNamespace(Addon=lambda: addon),
        "xbmcgui": SimpleNamespace(Dialog=lambda: object()), "xbmcvfs": SimpleNamespace(),
        "kodi_io": SimpleNamespace(KodiIO=lambda: object(), compare_file_size=lambda _: (32302, None, 32354, "")),
        "results_ui": SimpleNamespace(LIST=100, PAGE_SIZE=2, select=lambda *_: None),
    }):
        spec.loader.exec_module(app)
    return app


class Navigation(unittest.TestCase):
    def test_pages_rows_and_export_focus_are_restored(self):
        app = load_app()
        views, selected, exports = [], [], []
        answers = iter([("row", 2, 100), ("row", 1, 100), ("reports", 1, 200),
                        ("row", 0, 100), ("row", 1, 100), None])
        def picker(path, heading, subtitle, rows, actions, **opts):
            views.append((subtitle, [row[0] for row in rows], opts["selected"], opts["focus"]))
            return next(answers)
        app.select_results = picker
        app.D = SimpleNamespace(select=lambda *args: 1)
        app.browse_report("test", "summary", 5, lambda i: (str(i), "detail"),
                          selected.append, lambda: exports.append("redacted"),
                          lambda: exports.append("private"))
        self.assertEqual(views, [
            ("summary  ·  Page 1 of 3", ["0", "1", "32058"], 0, 100),
            ("summary  ·  Page 2 of 3", ["32057", "2", "3", "32058"], 1, 100),
            ("summary  ·  Page 2 of 3", ["32057", "2", "3", "32058"], 1, 100),
            ("summary  ·  Page 2 of 3", ["32057", "2", "3", "32058"], 1, 200),
            ("summary  ·  Page 1 of 3", ["0", "1", "32058"], 1, 100),
            ("summary  ·  Page 1 of 3", ["0", "1", "32058"], 1, 100),
        ])
        self.assertEqual(selected, [2, 1])
        self.assertEqual(exports, ["private"])

    def test_empty_page_can_still_export_and_exit(self):
        app = load_app()
        actions = iter([("reports", 0, 200), None])
        hits = []
        app.select_results = lambda *a, **k: next(actions)
        app.D = SimpleNamespace(select=lambda *args: 0)
        app.browse_report("empty", "summary", 0, lambda i: self.fail("unexpected row"),
                          lambda i: self.fail("unexpected detail"),
                          lambda: hits.append("redacted"), lambda: self.fail("unexpected private export"))
        self.assertEqual(hits, ["redacted"])

class Feedback(unittest.TestCase):
    def test_movie_comparison_carries_watched_status_and_source_without_inferring_unknowns(self):
        app = load_app()
        for value, want in ((0, "32029"), (2, "32028"), (None, "32008"),
                            (-1, "32008"), (True, "32008"), ("1", "32008")):
            path = "/source/Movies/Film.mkv"
            view = app.movie_file({"title": "Film", "playcount": value, "display_path": path}, path)
            self.assertEqual(view.fields[-1], (32275, want))
            self.assertEqual(len(view.column("First", app.tr)), 8)
            self.assertIn("/source/Movies", view.column("First", app.tr)[2])
            self.assertIn(want, view.column("First", app.tr)[-1])

    def test_home_keeps_scan_choices_direct_and_tools_keeps_its_home_focus(self):
        app = load_app()
        answers = iter([("row", 1, 100), ("row", 2, 100), None])
        tool_choices = iter([0, -1])
        visited = []
        def pick(path, title, subtitle, rows, actions, selected):
            self.assertEqual(rows, [("32001", "32078"), ("32002", "32210"), ("32202", "32211")])
            self.assertEqual(actions, ())
            visited.append(selected)
            return next(answers)
        app.select_results = pick
        app.D = SimpleNamespace(select=lambda *args, **kwargs: next(tool_choices))
        app.xbmcgui.DialogProgress = object
        app.KodiIO = lambda *args: object()
        app.ReadOnlyReview = lambda *args: SimpleNamespace(health=lambda export: visited.append("health"),
                                                         setup=lambda: self.fail("unexpected setup"))
        app.full = lambda review: visited.append("folders")
        app.main()
        self.assertEqual(visited, [0, "folders", 1, "health", 2])

    def test_kodi_video_source_inventory_distinguishes_empty_partial_and_failed(self):
        app = load_app()
        with patch.object(app, "rpc", return_value={"limits": {"start": 0, "end": 0, "total": 0}}):
            self.assertEqual(app.video_sources(), ())
        with patch.object(app, "rpc", return_value={"limits": {"start": 0, "end": 1, "total": 2},
                                                    "sources": [{"file": "/synthetic/Movies"}]}):
            self.assertEqual(app.video_sources(), ("/synthetic/Movies", None))
        with patch.object(app, "rpc", side_effect=RuntimeError):
            self.assertEqual(app.video_sources(), (None,))
            self.assertFalse(app.shows_hidden_files())

    def test_folder_setup_add_deduplicate_remove_and_start(self):
        app = load_app()
        options = []
        choices = iter((1, 1, 2, 0))
        app.D = SimpleNamespace(select=lambda title, rows, **kw: options.append((rows, kw["preselect"])) or next(choices))
        with patch.object(app, "pick_folder", side_effect=["/BW", "/BW", "/Other"]):
            self.assertEqual(app.choose_roots(), ["/Other"])
        self.assertEqual(options, [
            (["Start 1", "32080", "Remove /BW"], 0), (["Start 1", "32080", "Remove /BW"], 0),
            (["Start 2", "32080", "Remove /BW", "Remove /Other"], 0), (["Start 1", "32080", "Remove /Other"], 0)])

    def test_back_does_not_start_a_scan(self):
        app = load_app()
        app.D = SimpleNamespace(select=lambda *a, **k: -1)
        with patch.object(app, "pick_folder", return_value="/BW"):
            self.assertEqual(app.choose_roots(), [])
        app.D = SimpleNamespace(select=lambda *a, **k: self.fail("cancel should return to the start screen"))
        with patch.object(app, "pick_folder", return_value=None):
            self.assertEqual(app.choose_roots(), [])

    def test_filter_finds_late_group_without_rescan_or_changed_export(self):
        app = load_app()
        opts = iter([("filter", 1, 200), ("row", 0, 100),
                     ("reports", 0, 201), ("reports", 0, 201),
                     ("filter", 0, 200), None])
        views, seen, choices = [], [], iter([2, 1, 1])
        app.D = SimpleNamespace(input=lambda *a, **k: "harbor 2017", select=lambda *a: next(choices))
        def pick(path, title, summary, rows, actions, **kw):
            self.assertEqual(actions, [("32203", "filter"), ("32204", "reports")])
            views.append(rows)
            return next(opts)
        app.select_results = pick
        app.browse_report("Same movie ID", "353 groups", 353, lambda n: (str(n), ""),
                          lambda n: seen.append(n), lambda: None,
                          lambda: seen.append("all"), search_text=lambda n: "Harbor Signal 2017" if n == 352 else "Elsewhere 1995",
                          redact_group=lambda n: seen.append(("redacted", n)))
        self.assertEqual(views[1], [("352", "")])
        self.assertEqual(views[-1][0], ("0", ""))
        self.assertEqual(seen, [352, ("redacted", 352), "all"])

class Shortlist(unittest.TestCase):
    def test_shortlist_retains_choices_when_reopening_and_can_unmark(self):
        app = load_app()
        picked, callbacks = {}, {}
        entries = [entry(("movie", 1), "/A/cut A.mkv"), entry(("movie", 2), "/B/cut B.mkv")]
        views = []
        answers = iter([("mark", 1, 201), ("review", 1, 202),
                        ("row", 0, 100), None, None,
                        ("mark", 0, 200), None])
        app.select_results = lambda path,title,subtitle,rows,actions,**kw: (
            views.append((title,rows,actions)), next(answers))[1]
        details = []
        app.browse_review("Group", entries, picked, inspect=details.append, shortlist_checks=callbacks)
        self.assertEqual(picked, {("movie", 2): entries[1]})
        self.assertEqual(views[2][0], "32098")
        self.assertEqual(views[2][1], [("32100 · cut B.mkv", entries[1][1].pane(app.tr), "cut B.mkv")])
        self.assertEqual(views[2][2], (("32205", "mark"), ("32230", "paths")))
        self.assertEqual(details, [("movie", 2)])
        app.browse_review("Shortlist", None, picked, shortlist_checks=callbacks)
        self.assertFalse(picked)
        self.assertFalse(callbacks)

    def test_resolution_filter_combines_with_text_without_filtering_group_members(self):
        app = load_app()
        answers = iter([("filter", 0, 202), ("filter", 0, 202), ("row", 0, 100), None])
        choices = iter([1, 1, 0])
        app.D = SimpleNamespace(select=lambda *a, **k: next(choices),
                                input=lambda *a, **k: "beacon")
        hits = []
        app.select_results = lambda *a, **k: next(answers)
        app.browse_report("groups", "summary", 3, lambda i: (str(i), ""),
                          hits.append, lambda: None, lambda: None,
                          search_text=lambda i: ("elsewhere", "beacon mixed", "beacon same")[i],
                          facets=((32110, lambda i: i < 2),))
        self.assertEqual(hits, [1])

    def test_bad_or_missing_resolution_not_counted(self):
        app = load_app()
        for value in (None, "bad", [], {"video": "bad"}, {"video": [{"width": "1920", "height": 1080}]}):
            self.assertIsNone(app.resolution({"streamdetails": value}))
        self.assertEqual(app.resolution({"streamdetails": {
            "video": [{"width": 1920, "height": 1080}]}}), (1920, 1080))

    def test_preview_dispatches_only_highlighted_entry_from_group_and_shortlist(self):
        app = load_app()
        keys = [("movie", 1), ("movie", 2)]
        entries = [entry(key, f"/media/Cut {i}.mkv") for i, key in enumerate(keys)]
        picked, callbacks, calls = {}, {}, []
        review = SimpleNamespace(cleanup=lambda raw, label, evidence, count, at, **kw:
                                 calls.append((raw, evidence, count, at(0)[0])))
        inspect = app.inspect_group(review, keys, lambda i: (entries[i][1].path, entries[i][1].name), 32188, lambda i: "")
        views = []
        responses = iter([("row", 0, 100), ("mark", 0, 201), ("mark", 1, 201),
                          ("review", 1, 202), ("row", 1, 100), None, None])
        app.select_results = lambda *a, **kw: views.append((kw["selected"], kw["focus"])) or next(responses)
        app.browse_review("Group", entries, picked, inspect=inspect, shortlist_checks=callbacks)
        self.assertEqual(picked, dict(zip(keys, entries)))
        self.assertEqual(calls, [("/media/Cut 0.mkv", 32188, 1, "/media/Cut 1.mkv"),
                                 ("/media/Cut 1.mkv", 32188, 1, "/media/Cut 0.mkv")])
        self.assertEqual(views[-2:], [(1, 100), (1, 202)])


class Compare(unittest.TestCase):
    def test_two_files_compare_directly_and_back_restores_row_and_focus(self):
        app = load_app()
        entries = [entry(("movie", 1), "/A/one.mkv"), entry(("movie", 2), "/B/two.mkv")]
        steps = iter([("compare", 1, 200), ("paths", 0, 200), None, ("row", 1, 100), None])
        visited, reviewed, paths = [], [], []
        app.xbmc.getInfoLabel = lambda label: {"System.ScreenWidth": "1280", "System.ScreenHeight": "720"}[label]
        app.D = SimpleNamespace(select=lambda *a, **k: self.fail("two available rows need no chooser"))
        app.show_match = lambda title, details: paths.append(details)

        def select(path, title, subtitle, rows, actions, **kwargs):
            visited.append(kwargs)
            return next(steps)

        app.select_results = select
        shortlist = {}
        app.browse_review("Group", entries, shortlist, evidence="Same movie ID",
                          inspect=reviewed.append, shortlist_checks={})
        self.assertEqual(visited[0]["evidence"], "Same movie ID")
        left, right = visited[1]["columns"]
        self.assertEqual(left[:2], ["32223", "two.mkv"])
        self.assertEqual(right[:2], ["32224", "one.mkv"])
        self.assertEqual((visited[3]["selected"], visited[3]["focus"]), (1, 200))
        self.assertEqual(reviewed, [("movie", 2)])
        self.assertEqual(shortlist, {})
        self.assertIn("/B/two.mkv", paths[0])
        self.assertIn("/A/one.mkv", paths[0])

    def test_three_files_require_explicit_other_and_small_view_uses_text(self):
        app = load_app()
        entries = [entry(("movie", 1), "/a/Film.mkv"), entry(("movie", 2), "/b/Film.mkv"),
                   entry(("movie", 3), "/c/Film.mkv")]
        app.xbmc.getInfoLabel = lambda label: "640"
        app.xbmcgui.ListItem = lambda **kwargs: kwargs
        choices = []
        app.D = SimpleNamespace(select=lambda title, options, **kwargs: choices.extend(options) or 1)
        app.select_results = lambda *a, **k: self.fail("small displays use the readable fallback")
        compared = []
        app.show_match = lambda title, content: compared.append(content)
        app.compare_files(entries[0], entries, "Same movie ID")
        self.assertEqual([choice["label2"] for choice in choices], ["32191", "32191"])
        self.assertEqual(len(choices), 2)
        self.assertIn("/a/Film.mkv", compared[0])
        self.assertIn("/c/Film.mkv", compared[0])
        self.assertNotIn("/b/Film.mkv", compared[0])
        app.D.select = lambda *a, **k: -1
        app.compare_files(entries[0], entries, "Same movie ID")
        self.assertEqual(len(compared), 1)

    def test_missing_metadata_and_safe_full_long_path(self):
        app = load_app()
        name = "Long  film.mkv"
        path = "smb://user:secret@nas/" + "verylongfolder/" * 12 + "Near/" + name
        movie = {"display_path": path, "title": "A title", "runtime": True,
                 "streamdetails": {"video": [{"width": "1920", "height": 1080}]}}
        view = app.movie_file(movie, path)
        self.assertTrue(view.comparable)
        self.assertEqual([value for _, value in view.fields], ["32008"] * 5)
        self.assertIn("…", view.pane(app.tr))
        self.assertIn("Near", view.pane(app.tr))
        self.assertIn("Long  film.mkv", view.full(app.tr))
        self.assertEqual(view.path.count("verylongfolder"), 12)
        self.assertNotIn("secret", view.full(app.tr) + view.pane(app.tr))
        unavailable = app.movie_file({"title": "Unavailable", "display_path": "[non-file Kodi path]"},
                                     "plugin://provider/film")
        self.assertFalse(unavailable.comparable)
        self.assertEqual(unavailable.name, "Unavailable")
        self.assertIn(app.tr(32008), unavailable.full(app.tr))
