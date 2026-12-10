import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from report_export import make_private_report, private_path, save_private_report


class PrivateReportTests(unittest.TestCase):
    def test_full_export_contains_all_groups_paths_sizes_and_retained_warnings(self):
        copies = [rf"F:\Noir\Été (1947) - copy {i}.mkv" for i in range(32)]
        network = "smb://DOMAIN;alice:secret@media.local/Drama/Old.avi?token=abc#private"
        result = {"state": "partial", "found": 40, "hashed": 32, "read_bytes": 3072,
                  "warning_count": 5, "warnings": [(network, "unreadable_file")],
                  "groups": [{"paths": copies, "size": 96, "sha256": "not needed"}],
                  "possible": [{"title": "old", "year": None,
                                "files": [(network, 25), (r"G:\Drama\Old.mkv", 44)]}]}
        raw = make_private_report("full", result, roots=[r"F:\Noir", network], versions=("0.1.3", "22.0 Piers"))
        report = json.loads(raw)
        self.assertEqual(report["status"], "Partial")
        self.assertEqual(report["kodi_version"], "22.0")
        self.assertEqual(report["summary"]["warnings"], 5)
        self.assertEqual(report["warnings_not_retained"], 4)
        self.assertEqual(report["warnings"], [
            {"path": "smb://media.local/Drama/Old.avi", "code": "unreadable_file",
             "reason": "Could not inspect file"}])
        self.assertEqual(report["roots"], [r"F:\Noir", "smb://media.local/Drama/Old.avi"])
        exact, possible = report["groups"]
        self.assertEqual(exact["kind"], "exact")
        self.assertIn("SHA-256", exact["evidence"])
        self.assertEqual(exact["entries"], [{"path": p, "size_bytes": 96} for p in copies])
        self.assertEqual(possible["kind"], "filename_no_year")
        self.assertEqual(possible["entries"], [
            {"path": "smb://media.local/Drama/Old.avi", "size_bytes": 25},
            {"path": r"G:\Drama\Old.mkv", "size_bytes": 44}])
        for secret in ("secret", "token=abc", "#private", "DOMAIN;alice", "not needed"):
            self.assertNotIn(secret, raw)

    def test_quick_export_preserves_categories_does_not_use_internal_path_key(self):
        movies = [{"id": 1, "title": "First", "year": 1939, "runtime": 1200, "playcount": 0,
                   "path": "internal digest", "display_path": r"\\NAS\Films\First.avi",
                   "uniqueid": {"imdb": "internal imdb"}, "streamdetails": {"video": [{"width": 640, "height": 480}]}},
                  {"id": 2, "title": "First", "year": 1939, "path": "another internal digest",
                   "display_path": "nfs://nas/Film/First.mkv"},
                  {"id": 3, "title": "Dup entry", "path": "internal digest",
                   "display_path": r"\\NAS\Films\First.avi"}]
        raw = make_private_report("quick", {"same_path": [(1, 3)], "same_title_id": [(1, 2)],
                                           "title_year_hint": [(2, 3)]}, movies=movies)
        report = json.loads(raw)
        self.assertEqual(report["summary"]["movies_checked"], 3)
        self.assertEqual([g["kind"] for g in report["groups"]], ["same_path", "same_title_id", "title_year_hint"])
        self.assertEqual(report["groups"][1]["entries"][0], {
            "path": r"\\NAS\Films\First.avi", "title": "First", "year": 1939, "runtime_seconds": 1200,
            "playcount": 0, "width": 640, "height": 480})
        self.assertNotIn("size_bytes", raw)
        self.assertNotIn("internal", raw)

    def test_url_secrets_hidden_and_local_paths_not_treated_as_uris(self):
        cases = {
            "  HTTPS://username:password@host:443/path?query=hidden#frag|Authorization=hidden":
                "https://host:443/path",
            "https://host:443/stream|Cookie=secret": "https://host:443/stream",
            "smb://host/Été [1947].mkv#secret": "smb://host/Été [1947].mkv",
            "nfs://[2001:db8::1]/films/clip.mkv?secret=value": "nfs://[2001:db8::1]/films/clip.mkv",
            "smb://username:invalid-password/media": "[unavailable path]",
            "smb://username%40encoded%2Fpassword/media": "[unavailable path]",
            "http://host/https%3A%2F%2Fcredentials%40origin/path": "[unavailable path]",
            "stack://https://user:pass@host/film": "[non-file Kodi path]",
            r"\\?\F:\Old [tape]\Été.mkv": r"\\?\F:\Old [tape]\Été.mkv",
            "/mnt/Films/Question? Mark|Brackets [OK].mkv": "/mnt/Films/Question? Mark|Brackets [OK].mkv",
        }
        for raw, expected in cases.items():
            with self.subTest(expected=expected):
                self.assertEqual(private_path(raw), expected)

    def test_save_creates_new_utf8_report_without_touching_existing_paths(self):
        report = '{"example": "Été"}\n'
        with TemporaryDirectory() as dest, patch("report_export.uuid4", return_value=SimpleNamespace(hex="1234567890abc")):
            root = Path(dest)
            name = save_private_report(dest, report)
            self.assertTrue(name.endswith(".json"))
            self.assertEqual((root / name).read_bytes(), report.encode("utf-8"))
            with self.assertRaises(FileExistsError):
                save_private_report(dest, "{}")
            self.assertEqual((root / name).read_bytes(), report.encode("utf-8"))
            self.assertEqual(list(root.iterdir()), [root / name])
        for folder in ("", "relative", "smb://nas/share", "special://profile/"):
            with self.subTest(folder=folder), self.assertRaises(OSError):
                save_private_report(folder, "{}")

    def test_scan_to_private_report_keeps_source_files_and_unavailable_folder(self):
        from full_scan import scan_files
        from tests.test_full_scan import VirtualIO

        files = {"E:\\B&W\\left\\Example (1960).iso": b"exact-screening-image",
                 "E:\\B&W\\right\\Example (1960).iso": b"exact-screening-image",
                 "E:\\B&W\\right\\Example (1960).avi": b"different"}
        io = VirtualIO(dict(files))
        io.unavailable.add("E:\\Broken")
        roots = ["E:\\B&W", "E:\\Broken"]
        data = scan_files(roots, io)
        report = make_private_report("full", data, roots=roots)
        with TemporaryDirectory() as folder:
            p = Path(folder) / save_private_report(folder, report)
            saved = json.loads(p.read_text(encoding="utf-8"))
        self.assertEqual(saved["status"], "Partial")
        self.assertEqual(saved["warnings"][0]["path"], "E:\\Broken")
        self.assertEqual([g["kind"] for g in saved["groups"]], ["exact", "filename_year"])
        self.assertEqual(len(saved["groups"][0]["entries"]), 2)
        self.assertEqual(io.files, files)
