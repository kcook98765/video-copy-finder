"""Qualify dry run planning and final review without giving it a write-capable adapter."""
import ast
from hashlib import sha256
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
import xml.etree.ElementTree as ET

from dry_run import DRY_RUN, OPERATIONS, ignored_setting, plan_dry_run, render_developer, render_summary
from folder_inspection import folder_path
from full_scan import scan_files
from report_export import make_private_report, make_report
from tests.test_folder_inspection import VirtualVFS, adapter
from tests.test_results_navigation import load_app
from tests.test_windows_inspection import WindowsTree, metadata


def dangerous_api():
    api = SimpleNamespace()
    for name in ("delete", "rename", "copy", "mkdir", "mkdirs", "rmdir", "File"):
        setattr(api, name, Mock(side_effect=AssertionError(f"unexpected {name}")))
    return api


def fixtures(root):
    media = root / "Film"
    holding = root / "Holding"
    media.mkdir()
    holding.mkdir()
    selected = media / 'A \'quoted\' "film" [COLOR red] é.mkv'
    other = media / "Z Film copy.mkv"
    for path in (selected, other):
        path.write_bytes(b"synthetic identical fixture bytes")
    return media, holding, selected


def manifest(root):
    return {p.relative_to(root): (p.stat().st_mtime_ns, sha256(p.read_bytes()).hexdigest())
            for p in root.rglob("*") if p.is_file()}


def proposed_call(text):
    line = next(line for line in text.splitlines() if line.startswith("# success = "))
    return ast.parse(line[2:]).body[0].value


def translate(number):
    labels = {32236: "Delete (Dry Run)", 32237: "Move (Dry Run)", 32238: "Blocked",
              32241: "No files changed.", 32242: "Proposed source", 32245: "No exact call"}
    return labels.get(number, str(number) + (" {}" if number in (32263, 32264) else ""))


class SettingsTests(unittest.TestCase):
    def test_settings_have_only_the_dry_run_choice(self):
        xml = ET.parse(Path(__file__).resolve().parents[1] / "resources/settings.xml")
        settings = xml.findall(".//category[@id='file_actions']//setting")
        self.assertEqual({item.get("id") for item in settings}, {"delete_mode", "move_mode"})
        for setting in settings:
            self.assertEqual(setting.findtext("default"), DRY_RUN)
            self.assertEqual([item.text for item in setting.findall("./constraints/options/option")], [DRY_RUN])

    def test_extras_filter_defaults_off(self):
        xml = ET.parse(Path(__file__).resolve().parents[1] / "resources/settings.xml")
        setting = xml.find(".//category[@id='scan_options']//setting[@id='skip_extras']")
        self.assertIsNotNone(setting)
        self.assertEqual(setting.get("type"), "boolean")
        self.assertEqual(setting.findtext("default"), "false")

    def test_missing_and_corrupt_setting_cannot_change_the_mode(self):
        for operation in OPERATIONS:
            for value in (None, "", DRY_RUN, "Live", "render()", 7):
                with self.subTest(operation=operation, value=value):
                    ignored = ignored_setting(operation, lambda _: value)
                    self.assertEqual(ignored, value not in (None, "", DRY_RUN))
                    plan = plan_dry_run(operation, None, object(), setting_ignored=ignored)
                    self.assertEqual(plan.mode, DRY_RUN)
                    self.assertFalse(plan.exact_paths)
            self.assertTrue(ignored_setting(operation, {}.__getitem__))


class PlanningTests(unittest.TestCase):
    def test_verified_delete_and_same_filesystem_move_are_only_commented_source(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            media, holding, selected = fixtures(root)
            before = manifest(root)
            api = dangerous_api()
            io = adapter(api)
            with patch.object(io, "open", side_effect=AssertionError("dry run cannot open file content")):
                for op, name in (("delete", "delete"), ("move", "rename")):
                    with self.subTest(operation=op):
                        plan = plan_dry_run(op, str(selected), io, matched_bytes=True, scan_complete=True,
                                            scan_signature=io.signature(str(selected)),
                                            mappings=[(folder_path(str(media)), folder_path(str(holding)))])
                        self.assertFalse(plan.blockers)
                        self.assertTrue(plan.identity_matched)
                        text = render_developer(plan, translate)
                        call = proposed_call(text)
                        self.assertEqual((call.func.value.id, call.func.attr), ("xbmcvfs", name))
                        args = [node.value for node in call.args]
                        self.assertEqual(args, [str(selected)] + ([str(holding / selected.name)] if op == "move" else []))
                        self.assertNotIn("[COLOR", text)
                        self.assertIn(r"\x5b", text)
                        self.assertIn("No files changed.", render_summary(plan, translate))
            for handler in vars(api).values():
                handler.assert_not_called()
            self.assertEqual(before, manifest(root))
            self.assertFalse(list(holding.iterdir()))

    def test_blockers_for_scope_scan_identity_and_same_reference(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            media, _, selected = fixtures(root)
            named_directory = media / "actually-a-directory.mkv"
            named_directory.mkdir()
            io = adapter()
            kwargs = dict(matched_bytes=True, scan_complete=True, scan_signature=io.signature(str(selected)))
            cases = [
                (str(selected), {"scan_complete": False}, 32253),
                (str(selected), {"matched_bytes": False}, 32254),
                (str(selected), {"shared": True}, 32255),
                (str(named_directory), {}, 32256),
                (str(selected), {"scan_signature": None}, 32257),
                (str(selected), {"scan_signature": (34, 2, 3, 4, 5)}, 32162),
                (str(selected), {"reference": str(selected)}, 32261),
                (str(selected), {"reference": str(media / "Missing.mkv")}, 32262),
                (str(selected) + "/", {}, 32252),
                ([str(selected)], {}, 32252),
                ("/proc/Film.mkv", {}, 32252),
            ]
            for path, overrides, reason in cases:
                with self.subTest(reason=reason, path=path):
                    plan = plan_dry_run("delete", path, io, **dict(kwargs, **overrides))
                    self.assertIn(reason, plan.blockers)
                    self.assertFalse(plan.exact_paths)
                    self.assertNotIn("# success =", render_developer(plan, translate))

    def test_explicit_reference_with_another_name_for_same_posix_identity_is_blocked(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            _, _, selected = fixtures(root)
            sibling = root / "Alias.mkv"
            os.link(selected, sibling)
            io = adapter()
            plan = plan_dry_run("delete", str(selected), io, matched_bytes=True, scan_complete=True,
                                scan_signature=io.signature(str(selected)), reference=str(sibling))
            self.assertIn(32261, plan.blockers)

    def test_holding_conflict_overlap_missing_parent_and_different_device(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            media, holding, selected = fixtures(root)
            io = adapter()
            source, target = folder_path(str(media)), folder_path(str(holding))

            def move(raw, mappings):
                return plan_dry_run("move", str(raw), io, matched_bytes=True, scan_complete=True,
                                    scan_signature=io.signature(str(raw)), mappings=mappings)

            self.assertIn(32258, move(selected, []).blockers)
            self.assertIn(32157, move(selected, [(source, source)]).blockers)
            nested = media / "Nested"
            nested.mkdir()
            nested_file = nested / "Film.mkv"
            nested_file.write_bytes(b"synthetic")
            self.assertIn(32259, move(nested_file, [(source, target)]).blockers)
            blocked = holding / selected.name
            blocked.write_bytes(b"destination fixture sentinel")
            self.assertIn(32160, move(selected, [(source, target)]).blockers)
            self.assertEqual(blocked.read_bytes(), b"destination fixture sentinel")

            other = media / "Another.mkv"
            other.write_bytes(b"synthetic")
            real_list = io.inspect
            def other_drive(path, *args, **kwargs):
                stamp, entries, reason = real_list(path, *args, **kwargs)
                if path == target:
                    sig = stamp[1]
                    stamp = (stamp[0], (*sig[:3], sig[3] + 1, *sig[4:]))
                return stamp, entries, reason
            with patch.object(io, "inspect", side_effect=other_drive):
                self.assertIn(32260, move(other, [(source, target)]).blockers)

    def test_windows_alias_and_network_identity_are_unverified(self):
        tree = WindowsTree()
        src, dst = r"C:\Media", r"C:\Holding"
        raw = src + r"\Film.mkv"
        tree.nodes.update({src: metadata(2, directory=True), dst: metadata(3, directory=True),
                           raw: metadata(4, size=32)})
        with tree.use() as io:
            plan = plan_dry_run("move", raw, io, matched_bytes=True, scan_complete=True,
                                mappings=[(folder_path(src), folder_path(dst))])
        self.assertIn(32198, plan.blockers)
        self.assertIn(32257, plan.blockers)
        self.assertFalse(plan.exact_paths)

        base = "smb://fixture:do-not-disclose@nas/Movies/"
        io = adapter(VirtualVFS({base: ([], ["Film.mkv"])}))
        plan = plan_dry_run("delete", base + "Film.mkv", io, matched_bytes=True, scan_complete=True)
        self.assertIn(32257, plan.blockers)
        self.assertNotIn("do-not-disclose", repr(plan) + render_developer(plan, translate))
        self.assertFalse(plan.exact_paths)

    def test_untrusted_url_and_controls_are_withheld_in_both_renderers(self):
        for path in ("https://u:secret@nas/file?auth=secret",
                     "/media/smb%3A%2F%2Fu%3Asecret%40nas/Film.mkv",
                     "smb://nas/path%3Fauth%3Dsecret/Film.mkv",
                     "smb://u:secret@nas/Movie\x1b.mkv", r"\\u:secret@nas\share\Film.mkv"):
            with self.subTest(path=path):
                plan = plan_dry_run("delete", path, object())
                self.assertNotIn("secret", render_summary(plan, translate) + render_developer(plan, translate))
                self.assertFalse(plan.exact_paths)

    def test_scan_identity_is_available_to_the_ui_and_excluded_from_both_exports(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            media, _, selected = fixtures(root)
            signatures = {}
            result = scan_files([str(media)], adapter(), review_signatures=signatures)
            self.assertEqual(result["state"], "complete")
            self.assertIn(str(selected), signatures)
            public = make_report("full", result)
            private = make_private_report("full", result)
            for report in (public, private):
                self.assertNotIn(str(signatures[str(selected)]), report)
                self.assertNotIn("review_signatures", report)


class DryRunNavigation(unittest.TestCase):
    def test_addon_run_both_actions_with_corrupt_settings_and_no_vfs_writes(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            media, holding, _ = fixtures(root)
            before = manifest(root)
            api = dangerous_api()
            io = adapter(api)
            app = load_app()
            app.xbmcvfs = api
            app.KodiIO = lambda *args: io
            app.choose_roots = lambda: [str(media)]
            app.video_sources = lambda: []
            app.ADDON.getSettings = lambda: SimpleNamespace(getString=lambda _: "Live")
            app.xbmcgui.DialogProgress = lambda: SimpleNamespace(create=lambda *_: None, iscanceled=lambda: False,
                                                               close=lambda: None, update=lambda *_: None)
            review_class = app.ReadOnlyReview
            def configured(*args):
                review = review_class(*args)
                review.mappings.append((folder_path(str(media)), folder_path(str(holding))))
                return review
            app.ReadOnlyReview = configured
            messages, developer, screens = [], [], []
            app.D = SimpleNamespace(ok=lambda title, text: messages.append((title, text)),
                                    textviewer=lambda title, body, **kwargs: developer.append(body))
            app.tr = translate
            answers = iter([("row", 1, 100), ("row", 0, 100), ("row", 0, 100), ("row", 0, 100),
                            ("actions", 0, 202), ("row", 0, 100), ("developer", 0, 201), ("confirm", 0, 200),
                            ("row", 1, 100), ("developer", 0, 201), ("confirm", 0, 200),
                            None, None, None, None, None, None])
            def select(path, title, subtitle, rows, actions, **kwargs):
                screens.append((title, rows, kwargs))
                return next(answers)
            app.select_results = select
            app.main()
            self.assertEqual([proposed_call(text).func.attr for text in developer], ["delete", "rename"])
            self.assertEqual(messages, [("Delete (Dry Run)", "32268\nNo files changed."),
                                        ("Move (Dry Run)", "32268\nNo files changed.")])
            self.assertTrue(any("32267" in str(rows) for _, rows, _ in screens))
            for handler in vars(api).values():
                handler.assert_not_called()
            self.assertEqual(before, manifest(root))
            self.assertEqual(list(holding.iterdir()), [])

    def test_cancel_keeps_action_selection_and_does_not_show_completion(self):
        actions = iter([("row", 1, 100), None, None])
        views = []
        app = load_app()
        ui = app.ReadOnlyReview(SimpleNamespace(ok=lambda *a: self.fail("cancel showed completion")),
                                translate, lambda *a, **kw: views.append(kw) or next(actions),
                                lambda: SimpleNamespace(create=lambda *a: None, close=lambda: None,
                                                        iscanceled=lambda: False),
                                object(), lambda: ())
        ui._file_actions(None, matched_bytes=False, scan_complete=True, scan_signature=None,
                         shared=False, reference=None, media_roots=())
        self.assertEqual([item.get("selected") for item in views], [0, None, 1])

    def test_cancel_during_checks_restores_the_action_without_showing_a_plan(self):
        actions = iter([("row", 1, 100), None])
        views = []
        progress = SimpleNamespace(create=Mock(), close=Mock(), iscanceled=lambda: True)
        app = load_app()
        ui = app.ReadOnlyReview(SimpleNamespace(ok=Mock(), textviewer=Mock()), translate,
                                lambda *a, **kw: views.append(kw) or next(actions),
                                lambda: progress, object(), lambda: ())
        ui._file_actions("/Synthetic/Video.mkv", matched_bytes=True, scan_complete=True, scan_signature=None,
                         shared=False, reference=None, media_roots=())
        self.assertEqual([view["selected"] for view in views], [0, 1])
        progress.close.assert_called_once()
        ui.dialog.ok.assert_not_called()
        ui.dialog.textviewer.assert_not_called()
