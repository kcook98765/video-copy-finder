"""Exercise Scan selected folders through the add-on menu with simulated Kodi UI."""
import ast
from contextlib import contextmanager
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
from io import BytesIO
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch


SOURCE = Path(__file__).resolve().parents[1]
STRINGS = {
    int(number): ast.literal_eval(message)
    for number, message in re.findall(
        r'^msgctxt "#(\d+)"\nmsgid (".*")$',
        (SOURCE / "resources/language/resource.language.en_gb/strings.po").read_text(encoding="utf-8"),
        re.MULTILINE,
    )
}


@contextmanager
def kodi_app(dialog, progress, vfs, *, skip_extras=False):
    addon = SimpleNamespace(getLocalizedString=STRINGS.__getitem__,
                            getAddonInfo=lambda _: "synthetic",
                            getSettings=lambda: SimpleNamespace(getBool=lambda _: skip_extras))
    spec = spec_from_file_location("_test_full_scan_entry", SOURCE / "default.py")
    app = module_from_spec(spec)
    with patch.dict("sys.modules", {
        "xbmc": SimpleNamespace(), "xbmcaddon": SimpleNamespace(Addon=lambda: addon),
        "xbmcgui": SimpleNamespace(Dialog=lambda: dialog, DialogProgress=lambda: progress),
        "xbmcvfs": vfs, "results_ui": SimpleNamespace(LIST=100, PAGE_SIZE=10, select=None),
    }) as modules:
        modules.pop("kodi_io", None)
        spec.loader.exec_module(app)
        yield app


def snapshot(root):
    return {
        path.relative_to(root): (path.stat().st_mode, path.stat().st_mtime_ns,
                                 sha256(path.read_bytes()).hexdigest() if path.is_file() else None)
        for path in root.rglob("*")
    }


class FullScanEntryTests(unittest.TestCase):
    def test_menu_reports_depth_limit_and_cancellation(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            deep = root.joinpath(*(["nested"] * 41))
            deep.mkdir(parents=True)
            (deep / "outside.mkv").write_bytes(b"outside the depth limit")
            before = snapshot(root)
            for cancelled, label, warning in ((False, "Incomplete", "1 warnings"),
                                               (True, "Cancelled", "0 warnings")):
                with self.subTest(cancelled=cancelled):
                    dialog = Mock()
                    dialog.select.side_effect = [0, 0, 0]
                    dialog.browseSingle.return_value = folder
                    progress = Mock()
                    progress.iscanceled.return_value = cancelled
                    with kodi_app(dialog, progress, SimpleNamespace()) as app:
                        app.select_results = Mock(side_effect=[
                            ("row", 1, 100), ("row", 2, 100), None, None,
                        ])
                        app.main()
                    summary = app.select_results.call_args_list[1].args[2]
                    self.assertEqual(summary, f"{label} · 0 videos · 0 compared · "
                                              f"0 identical groups · {warning}")
                    if not cancelled:
                        self.assertIn("Reached the scan’s folder depth limit.",
                                      dialog.textviewer.call_args.args[1])
                    progress.close.assert_called_once_with()
            self.assertEqual(snapshot(root), before)

    def test_menu_scans_two_local_roots_with_no_library_and_keeps_inputs(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            first, second, sibling = (root / name for name in ("First", "Second", "Outside"))
            for directory in (first, second, sibling, first / "extras"):
                directory.mkdir(parents=True)
            payload = b"a" * (2**20 + 13)
            fixtures = {
                first / "Beacon Candidate.avi": payload,
                second / "Beacon Reference.mkv": payload,
                second / "Other Feature.avi": payload[:-1] + b"x",
                first / "poster.jpg": payload,
                first / "extras/Extra.avi": payload,
                sibling / "Outside.avi": payload,
            }
            for path, data in fixtures.items():
                path.write_bytes(data)
            before = snapshot(root)
            dialog = Mock()
            dialog.select.side_effect = [0, 0, 1, 0, 0, 0]
            dialog.browseSingle.side_effect = [str(first), str(second)]
            progress = Mock()
            progress.iscanceled.return_value = False

            with kodi_app(dialog, progress, SimpleNamespace(), skip_extras=True) as app:
                app.rpc = Mock(side_effect=AssertionError("Scan should not query the library"))
                app.select_results = Mock(side_effect=[
                    ("row", 1, 100), ("row", 0, 100), None, None, None,
                ])
                app.main()
                calls = app.select_results.call_args_list
                app.rpc.assert_not_called()

            _, title, summary, rows, _ = calls[1].args
            self.assertEqual(title, "Scan selected folders")
            self.assertEqual(summary, "Complete · 3 videos · 3 compared · 1 identical groups · "
                                      "0 warnings · Extras subfolders skipped: 1")
            self.assertEqual(rows[0][0], "Identical files (1)")
            exact_rows = calls[2].args[3]
            self.assertEqual(len(exact_rows), 1)
            self.assertIn("Beacon Candidate.avi", exact_rows[0][1])
            self.assertIn("Beacon Reference.mkv", exact_rows[0][1])
            self.assertNotIn("Other Feature.avi", exact_rows[0][1])
            progress.close.assert_called_once_with()
            self.assertEqual(snapshot(root), before)

    def test_menu_distinguishes_network_warnings_and_redacts_credentials(self):
        root = "smb://fixture-user:fixture-pass@test-host/media/"
        files = ["changed.mkv", "good.mkv", "missing.mkv", "short.mkv"]
        stamps = {}
        opens = []

        def stat(path):
            stamps[path] = stamps.get(path, 0) + 1
            changed = path.endswith("changed.mkv") and stamps[path] == 3
            return SimpleNamespace(st_size=lambda: 3, st_mtime=lambda: 2 if changed else 1,
                                   st_ctime=lambda: 1)

        def open_file(path):
            name = path.rsplit("/", 1)[1]
            opens.append(name)
            if name == "missing.mkv":
                raise RuntimeError("fixture unavailable")
            stream = BytesIO(b"ab" if name == "short.mkv" else b"abc")
            return SimpleNamespace(readBytes=stream.read, close=stream.close)

        vfs = SimpleNamespace(
            exists=lambda path: path != root + "dead/",
            listdir=lambda path: (["dead", "empty"], files) if path == root else ([], []),
            Stat=stat, File=open_file,
        )
        dialog = Mock()
        dialog.select.side_effect = [0, 0, 0, 0]
        dialog.browseSingle.return_value = root
        progress = Mock()
        progress.iscanceled.return_value = False

        with kodi_app(dialog, progress, vfs) as app:
            app.select_results = Mock(side_effect=[
                ("row", 1, 100), ("row", 2, 100), ("reports", 2, 100), None, None,
            ])
            app.export_report = Mock()
            app.main()
            args = app.select_results.call_args_list[1].args
            report = app.make_report("full", app.export_report.call_args.args[1], sources=("smb",))

        self.assertEqual(args[2], "Incomplete · 4 videos · 1 compared · 0 identical groups · 5 warnings")
        self.assertEqual(opens, files)
        _, warnings = dialog.textviewer.call_args.args
        for message in ("This folder is unavailable.", "Folder listing unverified.",
                        "The file changed during the scan.", "Could not read the file contents.",
                        "The file is unverified because the read returned a different byte count."):
            self.assertIn(message, warnings)
        for code in ("Folder unavailable", "Folder listing unverified", "File changed during scan",
                     "Read failed", "File byte count unverified"):
            self.assertIn(code, report)
        for text in (warnings, str(dialog.select.call_args_list), report):
            self.assertNotIn("fixture-user", text)
            self.assertNotIn("fixture-pass", text)
        self.assertNotIn("test-host", report)
        self.assertNotIn("changed.mkv", report)
