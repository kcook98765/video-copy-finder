"""Regression for same-drive separator aliases in the two read-only scan routes."""
from io import BytesIO
import unittest
from unittest.mock import patch

from file_views import file_path
from full_scan import scan_files
from matcher import classify
from paths import scan_path_identity
from quick_scan import read_movies


class ScanIdentity(unittest.TestCase):
    def test_identity_is_narrow_and_not_a_read_authorization(self):
        paths = (r"\\NAS\Share\film.mkv", "//NAS/Share/film.mkv", "smb://nas/films//film.mkv",
                 "nfs://nas/films//film.mkv", "/tmp//film.mkv", r"\\?\X:\media\film.mkv")
        alias = "x://media/Film.mkv"
        with patch("paths._WINDOWS", True):
            self.assertEqual(scan_path_identity(alias), r"X:\media\Film.mkv")
            self.assertNotEqual(scan_path_identity(alias), scan_path_identity("X:/media/film.mkv"))
            for path in paths:
                self.assertEqual(scan_path_identity(path), path)
            self.assertIsNone(file_path(alias))  # unchanged cleanup verification gate
        with patch("paths._WINDOWS", False):
            self.assertEqual(scan_path_identity(alias), alias)

    def test_kodi_library_slash_aliases_are_shared_path_not_distinct_title_copies(self):
        files = ("X:/media/Film.mkv", "X://media/Film.mkv")
        def rpc(method, params):
            self.assertEqual(method, "VideoLibrary.GetMovies")
            return {"limits": {"start": 0, "end": 2, "total": 2},
                    "movies": [dict(movieid=i + 1, title="Film", year=1999, uniqueid={"imdb": "tt123"}, file=path)
                               for i, path in enumerate(files)]}
        raw = {}
        with patch("paths._WINDOWS", True):
            report = classify(read_movies(rpc, review_paths=raw))
        self.assertEqual(report, dict(same_path=[(1, 2)], same_title_id=[], title_year_hint=[]))
        self.assertEqual(raw, {1: files[0], 2: files[1]})

    def test_selected_folders_count_one_file_per_windows_drive_path(self):
        class IO:
            def listdir(self, path, **_):
                if path.endswith("outer"):
                    return [path + "/media"], []
                return [], [path + "/Film.mkv", path + "/copy.mkv"]
            def open(self, path):
                return BytesIO(b"same")
            def signature(self, path):
                return (4,)

        with patch("paths._WINDOWS", True):
            report = scan_files(["X:/outer", "X://outer\\media", "X:/outer/media"], IO())
        self.assertEqual(report["state"], "complete")
        self.assertEqual(report["found"], 2)
        self.assertEqual(len(report["groups"]), 1)
        self.assertEqual(report["groups"][0]["paths"], ["X:/outer/media/Film.mkv", "X:/outer/media/copy.mkv"])
