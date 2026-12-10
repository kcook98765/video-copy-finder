"""Exercise report paging and browser return state without a Kodi process."""
import importlib.util
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch


def load_app():
    src = Path(__file__).resolve().parents[1] / "default.py"
    addon = SimpleNamespace(getLocalizedString=lambda n: "Page {} of {}" if n == 32063 else str(n),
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
