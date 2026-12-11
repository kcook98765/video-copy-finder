"""Exercise report paging and browser return state without a Kodi process."""
import importlib.util
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch


def load_app():
    src = Path(__file__).resolve().parents[1] / "default.py"
    addon = SimpleNamespace(getLocalizedString=lambda n: "Page {} of {}" if n == 32063 else ("Start {}" if n == 32081 else str(n)),
                            getAddonInfo=lambda _: "synthetic")
    spec = importlib.util.spec_from_file_location("_test_vcf_default", src)
    app = importlib.util.module_from_spec(spec)
    with patch.dict("sys.modules", {
        "xbmc": SimpleNamespace(), "xbmcaddon": SimpleNamespace(Addon=lambda: addon),
        "xbmcgui": SimpleNamespace(Dialog=lambda: object()), "xbmcvfs": SimpleNamespace(),
        "kodi_io": SimpleNamespace(KodiIO=lambda: object()),
        "results_ui": SimpleNamespace(LIST=100, PAGE_SIZE=2, select=lambda *_: None),
    }):
        spec.loader.exec_module(app)
    return app


class Navigation(unittest.TestCase):
    def test_pages_rows_and_export_focus_are_restored(self):
        app = load_app()
        views, selected, exports = [], [], []
        answers = iter([("row", 2, 100), ("row", 1, 100), ("private", 1, 201),
                        ("row", 0, 100), ("row", 1, 100), None])
        def picker(path, heading, subtitle, rows, actions, **opts):
            views.append((subtitle, [row[0] for row in rows], opts["selected"], opts["focus"]))
            return next(answers)
        app.select_results = picker
        app.browse_report("test", "summary", 5, lambda i: (str(i), "detail"),
                          selected.append, lambda: exports.append("redacted"),
                          lambda: exports.append("private"))
        self.assertEqual(views, [
            ("summary  ·  Page 1 of 3", ["0", "1", "32058"], 0, 100),
            ("summary  ·  Page 2 of 3", ["32057", "2", "3", "32058"], 1, 100),
            ("summary  ·  Page 2 of 3", ["32057", "2", "3", "32058"], 1, 100),
            ("summary  ·  Page 2 of 3", ["32057", "2", "3", "32058"], 1, 201),
            ("summary  ·  Page 1 of 3", ["0", "1", "32058"], 1, 100),
            ("summary  ·  Page 1 of 3", ["0", "1", "32058"], 1, 100),
        ])
        self.assertEqual(selected, [2, 1])
        self.assertEqual(exports, ["private"])

    def test_empty_page_can_still_export_and_exit(self):
        app = load_app()
        actions = iter([("redacted", 0, 200), ("back", 0, 202)])
        hits = []
        app.select_results = lambda *a, **k: next(actions)
        app.browse_report("empty", "summary", 0, lambda i: self.fail("unexpected row"),
                          lambda i: self.fail("unexpected detail"),
                          lambda: hits.append("redacted"), lambda: self.fail("unexpected private export"))
        self.assertEqual(hits, ["redacted"])

class Feedback(unittest.TestCase):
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
        choices = iter((0, 0, 0, 2, 1))
        app.D = SimpleNamespace(select=lambda title, rows, **kw: options.append(rows) or next(choices),
                                yesno=lambda *_: True)
        with patch.object(app, "pick_folder", side_effect=["/BW", "/BW", "/Other"]):
            self.assertEqual(app.choose_roots(), ["/Other"])
        self.assertEqual(options, [
            ["32080"], ["32080", "Start 1", "/BW"], ["32080", "Start 1", "/BW"],
            ["32080", "Start 2", "/BW", "/Other"], ["32080", "Start 1", "/Other"]])

    def test_back_does_not_start_a_scan(self):
        app = load_app()
        choices = iter((0, -1))
        app.D = SimpleNamespace(select=lambda *a, **k: next(choices))
        with patch.object(app, "pick_folder", return_value="/BW"):
            self.assertEqual(app.choose_roots(), [])

    def test_filter_finds_late_group_without_rescan_or_changed_export(self):
        app = load_app()
        opts = iter([("filter", 1, 202), ("row", 0, 100),
                     ("redact_group", 0, 203), ("private", 0, 201),
                     ("filter", 0, 202), None])
        views, seen = [], []
        app.D = SimpleNamespace(input=lambda *a, **k: "harbor 2017", select=lambda *a: 1)
        app.select_results = lambda path, title, summary, rows, actions, **kw: views.append(rows) or next(opts)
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
        picked = {}
        entries = [(("movie", 1), "cut A", "/A/cut.mkv"),
                   (("movie", 2), "cut B", "/B/cut.mkv")]
        views = []
        answers = iter([("row", 1, 100), ("review", 1, 201),
                        ("details", 0, 200), None, None,
                        ("row", 0, 100), None])
        app.select_results = lambda path,title,subtitle,rows,actions,**kw: (
            views.append((title,rows,actions)), next(answers))[1]
        details = []
        app.show_match = lambda title, text: details.append(text)
        app.browse_review("Group", 32106, entries, picked, comparison="both")
        self.assertEqual(picked, {("movie", 2): entries[1]})
        self.assertEqual(views[2][0], "32098")
        self.assertEqual(views[2][1], [("32100 · cut B", "/B/cut.mkv")])
        self.assertIn(("32120", "preview"), views[2][2])
        self.assertEqual(details, ["/B/cut.mkv"])
        app.browse_review("Shortlist", 32107, None, picked)
        self.assertFalse(picked)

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
        entries = [(key, f"Cut {i}", f"/media/Cut {i}.mkv") for i, key in enumerate(keys)]
        picked, callbacks, calls = {}, {}, []
        review = SimpleNamespace(cleanup=lambda raw, label, evidence, count, at, **kw:
                                 calls.append((raw, evidence, count, at(0)[0])))
        inspect = app.inspect_group(review, keys, lambda i: (entries[i][2], entries[i][1]), 32188)
        responses = iter([("preview", 0, 203), ("row", 0, 100), ("row", 1, 100),
                          ("review", 1, 200), ("preview", 1, 200), None, None])
        app.select_results = lambda *a, **kw: next(responses)
        app.browse_review("Group", 32106, entries, picked, inspect=inspect, shortlist_checks=callbacks)
        self.assertEqual(picked, dict(zip(keys, entries)))
        self.assertEqual(calls, [("/media/Cut 0.mkv", 32188, 1, "/media/Cut 1.mkv"),
                                 ("/media/Cut 1.mkv", 32188, 1, "/media/Cut 0.mkv")])
