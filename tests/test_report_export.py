from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
import unittest

from report_export import make_report, save_report, source_type


class ExportReportTests(unittest.TestCase):
    def test_accepted_fields_not_raw_private_data(self):
        private="smb://secret_user:secret_pass@nas-livingroom/Secret Title.avi"
        data={"state":"partial","found":43,"hashed":18,"exact":1,"possible":2,"warning_count":3,
              "warning_codes":["read_failed","unavailable_folder",private],"path":private,
              "hostname":"nas-livingroom","sha256":"deadbeef","title":"Secret Title"}
        result=make_report("full",data,sources=["smb",private],versions=("0.1.2","21.3 (personalhost)"),
                           match="filename_year", entries=2)
        for secret in (private,"Secret Title","nas-livingroom","secret_pass","deadbeef","personalhost"):
            self.assertNotIn(secret,result)
        self.assertIn("Add-on: 0.1.2 | Kodi: 21.3",result)
        self.assertIn("Verified groups: 1", result)
        self.assertIn("Possible groups: 2", result)
        self.assertIn("Sources: Other/unknown, SMB", result)
        self.assertIn("Selected match: Normalized filenames and year match", result)
        self.assertIn("Files: File 1, File 2", result)
        self.assertIn("Other or not individually listed: 1",result)

    def test_quick_summary_keeps_shared_path_distinct(self):
        report=make_report("quick",{"state":"complete","movies":10,"same_path":1,
                "same_title_id":2,"title_year_hint":3},sources=["local"],match="same_path",entries=2)
        self.assertIn("Shared-path groups: 1",report)
        self.assertIn("Entries in group: 2",report)
        self.assertNotIn("Files: ",report)
        self.assertNotIn("Selected match:",make_report("quick",{"state":"complete"}))

    def test_hash_result_does_not_export_the_hash(self):
        result=make_report("full",{"state":"complete","sha256":"fff123"},match="exact",entries=15)
        self.assertNotIn("fff123",result)
        self.assertIn("additional files omitted",result)
        self.assertNotIn("File 13",result)

    def test_create_exclusive_new_report_and_keep_existing_file(self):
        report=make_report("full",{"state":"complete"})
        with TemporaryDirectory() as dest, patch("report_export.uuid4",return_value=SimpleNamespace(hex="abcdef012345abcdef")):
            root=Path(dest); unrelated=root/"keep.txt"; unrelated.write_text("original")
            name=save_report(dest,report)
            self.assertEqual((root/name).read_bytes(),report.encode("ascii"))
            with self.assertRaises(FileExistsError):
                save_report(dest,"different")
            self.assertEqual((root/name).read_bytes(),report.encode("ascii"))
            self.assertEqual(unrelated.read_text(),"original")
            self.assertEqual(len(list(root.iterdir())),2)

    def test_unsupported_and_cancelled_destination_does_not_write(self):
        for folder in ("", "relative", "smb://secret@nas/share", "nfs://nas/share"):
            with self.subTest(folder=folder), self.assertRaises(OSError):
                save_report(folder,"ignore")
        self.assertEqual(source_type("smb://someone:password@nas/share"),"smb")
        self.assertEqual(source_type("stack://private-uri"),"other")
        self.assertEqual(source_type("/mnt/one"),"local")

    def test_existing_symlink_is_not_followed(self):
        with TemporaryDirectory() as dest, patch("report_export.uuid4",return_value=SimpleNamespace(hex="abcdef012345abcdef")):
            root=Path(dest); media=root/"keep.mkv"; media.write_bytes(b"do not change")
            output=root/"video-copy-finder-report-abcdef012345.txt"
            try:
                output.symlink_to(media)
            except (OSError, NotImplementedError):
                self.skipTest("symlinks unavailable on this filesystem")
            with self.assertRaises(FileExistsError):
                save_report(dest,"new report")
            self.assertTrue(output.is_symlink())
            self.assertEqual(media.read_bytes(),b"do not change")
