import tempfile
import unittest
from pathlib import Path

from folder_picker import pick_folder


class FakeDialog:
    def __init__(self, root, responses):
        self.root = root
        self.responses = iter(responses)
        self.modal_count = 0
        self.views = []
        self.messages = []
        self.browse = []

    def select(self, title, options, preselect=-1):
        self.modal_count += 1
        self.views.append((title, options, preselect))
        return next(self.responses)

    def browseSingle(self, kind, heading, shares):
        self.browse.append((kind, heading, shares))
        return self.root

    def ok(self, title, message):
        self.messages.append((title, message))


class FakeIO:
    def __init__(self, paths):
        self.paths = paths
        self.calls = []

    def listdir(self, path):
        self.calls.append(path)
        children = self.paths[path]
        if isinstance(children, Exception):
            raise children
        return children, ["scanner-must-not-show-this.mkv"]


class PickerTest(unittest.TestCase):
    def test_windows_drive_subfolder_sorted_with_exact_path(self):
        drive = "D:\\"
        films = drive + "Genre folders"
        chosen = films + "\\B&W"
        dlg = FakeDialog(drive, [1, 2, 0])
        io = FakeIO({drive: [drive+"Z", films], films: [chosen], chosen: []})
        self.assertEqual(pick_folder(dlg, io, "Folders"), chosen)
        self.assertEqual([x[1:] for x in dlg.views], [
            (["Scan this folder", "› Genre folders", "› Z"], 1),
            (["Scan this folder", "Up one level", "› B&W"], 2),
            (["Scan this folder", "Up one level"], 0),
        ])
        self.assertEqual(io.calls, [drive, films, chosen])

    def test_windows_unc_with_non_ascii_and_back_restores_focus(self):
        root = r"\\server\media"
        alpha, beta = root + r"\A", root + r"\Époque"
        dlg = FakeDialog(root, [2, 1, 1, -1, -1])
        io = FakeIO({root: [beta, alpha], alpha: [], beta: []})
        self.assertIsNone(pick_folder(dlg, io, "Folders"))
        self.assertEqual(io.calls, [root, beta, root, alpha, root])
        self.assertEqual([v[2] for v in dlg.views], [1, 0, 2, 0, 1])

    def test_vfs_preserves_exact_credentials_for_read_but_never_labels(self):
        root = "smb://user:SECRET@nas/Share/"
        child = root + "B%26W%20%5BCOLOR%5D"
        outside = "smb://wrong:ANOTHER-SECRET@outside/Share/"
        other_child = root+"foo/bar"
        for scheme in ("smb", "nfs"):
            use = lambda p: p.replace("smb://", scheme + "://")
            dlg = FakeDialog(use(root), [1, 0])
            io = FakeIO({use(root): [use(child), use(outside), use(other_child), use(root+"%2E%2E")],
                         use(child): []})
            self.assertEqual(pick_folder(dlg, io, "Folders"), use(child))
            display = repr(dlg.views)
            for secret in ("SECRET", "user:", "outside", "foo/bar", "[COLOR]"):
                self.assertNotIn(secret, display)
            self.assertIn("› B&W ［COLOR］", display)
            self.assertNotIn("scanner-must-not-show", display)

    def test_unavailable_child_recovers_and_back_at_root_never_scans(self):
        root, child = "/drive", "/drive/Offline"
        dlg = FakeDialog(root, [1, -1])
        io = FakeIO({root: [child], child: OSError("backend error with PRIVATE detail")})
        self.assertIsNone(pick_folder(dlg, io, "Folders"))
        self.assertEqual(len(dlg.messages), 1)
        self.assertNotIn("PRIVATE", repr(dlg.messages))
        self.assertEqual(dlg.views[-1][2], 1)

    def test_unavailable_root_has_no_scan_action(self):
        dlg = FakeDialog("/drive", [])
        self.assertIsNone(pick_folder(dlg, FakeIO({"/drive": OSError()}), "Folders"))
        self.assertEqual(dlg.views, [])
        self.assertEqual(len(dlg.messages), 1)

    def test_can_browse_drives_and_network_or_confirm_named_root(self):
        dlg = FakeDialog("/drive", [1, 0])
        self.assertEqual(pick_folder(dlg, FakeIO({"/drive": []}), "Folders",
                                     browse_sources_label="Video sources",
                                     browse_drives_label="Drives and network"), "/drive")
        self.assertEqual(dlg.browse, [(0, "Folders", "")])

    def test_os_paths_select_exact_local_leaf_and_leave_tree_unchanged(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            library = root/"1 Black & White"
            library.mkdir()
            movie = library/"test.mkv"
            movie.write_bytes(b"test media fixture")
            class LocalIO:
                def listdir(self, path):
                    return ([str(p) for p in Path(path).iterdir() if p.is_dir()], [])
            dlg = FakeDialog(str(root), [1, 0])
            self.assertEqual(pick_folder(dlg, LocalIO(), "Folders"), str(library))
            self.assertEqual(movie.read_bytes(), b"test media fixture")

    def test_cancel_before_selecting_root_is_no_op(self):
        dlg = FakeDialog("", [])
        io = FakeIO({})
        self.assertIsNone(pick_folder(dlg, io, "Folders"))
        self.assertEqual(io.calls, [])


if __name__ == "__main__":
    unittest.main()
