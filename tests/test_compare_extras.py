"""Exercise Extras labels in normal and low-resolution Compare views."""
from types import SimpleNamespace
import unittest

from tests.test_results_navigation import entry, load_app


class CompareExtras(unittest.TestCase):
    def test_exact_ancestor_name_by_source_type(self):
        cases = {
            "/Movies/eXtRaS/sub/Scene.mkv": True,
            r"C:\Movies\Extras\Scene.mkv": True,
            r"\\nas\share\Extras\Scene.mkv": True,
            r"\\Extras\share\Scene.mkv": False,
            "smb://viewer:password@nas/share/%45xtras/Scene.mkv": True,
            "nfs://nas/export/Extras/scenes/Scene.mkv": True,
            "/Movies/Extras Collection/Scene.mkv": False,
            "/Movies/Extras.mkv": False,
            r"/Movies/name\Extras/Scene.mkv": False,
            "nfs://nas/export/name%2FExtras/Scene.mkv": False,
            "smb://Extras/share/Scene.mkv": False,
            "stack:///Extras/Scene.mkv": False,
        }
        for path, expected in cases.items():
            with self.subTest(path=path):
                self.assertEqual(entry(("file", path), path)[1].in_extras, expected)

    def test_compare_wide_and_fallback_associate_label_with_only_matching_side(self):
        left = entry(("file", 1), "smb://viewer:password@nas/share/%45xtras/Scene.mkv")
        right = entry(("file", 2), "/Movies/Scene.mkv")
        app = load_app()
        app.tr = lambda label: {32223: "Focused file", 32224: "Other file",
                                32276: "In Extras"}.get(label, str(label))
        for width in ("1920", "1024"):
            with self.subTest(width=width):
                app.xbmc = SimpleNamespace(getInfoLabel=lambda key: (
                    width if key == "System.ScreenWidth" else "1080"))
                views, path_views = [], []
                app.select_results = lambda *args, **kw: views.append(kw["columns"])
                app.show_match = lambda _, detail: path_views.append(detail)
                app.compare_files(left, [left, right], "Synthetic evidence")
                if width == "1920":
                    self.assertEqual(views[0][0][0], "Focused file  ·  In Extras")
                    self.assertEqual(views[0][1][0], "Other file")
                    self.assertNotIn("password", str(views))
                else:
                    self.assertEqual(views, [])
                    self.assertIn("Focused file\nScene.mkv\nIn Extras\n", path_views[0])
                    self.assertNotIn("In Extras", path_views[0].split("Other file\n", 1)[1])
                    self.assertNotIn("password", path_views[0])
