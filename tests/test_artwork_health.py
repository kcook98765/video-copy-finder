"""Bounded, metadata-only Folder Health artwork inspection and menus."""
from pathlib import Path
import base64
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from folder_inspection import BYTES_PER_MB, TOP, artwork_over, folder_health, folder_path
from health_artwork import PAGE, Preview, matching
from review_ui import ReadOnlyReview
from tests.test_folder_inspection import adapter


class ArtworkHealthTest(unittest.TestCase):
    def test_filter_counts_all_observed_matches_and_keeps_top_paths(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            child = root / "Subfolder"
            child.mkdir()
            for n in range(TOP + 4):
                with (child / f"poster-{n}.png").open("wb") as f:
                    f.truncate(BYTES_PER_MB + 1 + n)
            with (root / "exactly.jpg").open("wb") as f:
                f.truncate(BYTES_PER_MB)
            (root / "Movie.nfo").write_text("Not artwork", encoding="utf-8")
            result = folder_health(folder_path(temp), adapter())
        expected_child = sum(BYTES_PER_MB + 1 + n for n in range(TOP + 4))
        self.assertEqual(result["state"], "complete")
        self.assertEqual(result["root_art_size"], expected_child + BYTES_PER_MB)
        self.assertEqual(result["art_folders"][1][1], expected_child)
        count, rows = artwork_over(result, 1)
        self.assertEqual((count, len(rows)), (TOP + 4, TOP))
        self.assertEqual(rows[0][0], BYTES_PER_MB + TOP + 4)
        self.assertEqual(artwork_over(result, 2), (0, []))

    def test_health_entry_opens_browser_using_single_scan(self):
        with TemporaryDirectory() as temp:
            (Path(temp) / "small.png").write_bytes(b"small")
            dialog = SimpleNamespace(select=lambda *_, **__: 0, yesno=lambda *_: False)
            formats = {32344: "{}: {} checked, {} complete, {} found",
                       32347: "{} of {} entries, depth {}", 32287: "Artwork {:.2f} MB ({:,} bytes)"}
            progress = lambda: SimpleNamespace(create=lambda *_: None, iscanceled=lambda: False,
                                               update=lambda *_: None, close=lambda: None)
            review = ReadOnlyReview(dialog, lambda key: formats.get(key, str(key)), None,
                                    progress, adapter(), lambda: ())
            browse = SimpleNamespace(browse=unittest.mock.Mock())
            with patch.dict(sys.modules, {"health_window": browse}), \
                 patch.object(review, "_choose_folder", return_value=folder_path(temp)), \
                 patch("review_ui.folder_health", wraps=folder_health) as scan:
                review.health(unittest.mock.Mock())
            scan.assert_called_once()
            browse.browse.assert_called_once()
            _title, _root, counts, result, report, *_ = browse.browse.call_args.args
            self.assertIn("1 checked, 1 complete, 1 found", counts)
            self.assertIn("2 of 4096 entries, depth 16", report)
            self.assertIn("Artwork 0.00 MB (5 bytes)", report)
            self.assertEqual(len(result["art_rows"]), 1)

    def test_314_movie_folders_all_artwork_separate_from_size_filter_and_page_size(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            for n in range(314):
                directory = root / f"Movie {n}"
                directory.mkdir()
                with (directory / "poster.png").open("wb") as handle:
                    handle.truncate(BYTES_PER_MB + 24 if n < 2 else 10)
            result = folder_health(folder_path(temp), adapter())
        self.assertEqual(result["scan_counts"][:2], (315, 315))
        self.assertEqual(result["state"], "complete")
        self.assertEqual(result["counts"], (314, 315))
        self.assertEqual(len(matching(result["art_rows"], 1)), 2)
        self.assertEqual(len(matching(result["art_rows"], None)), 314)
        self.assertEqual(len(result["art_rows"][:PAGE]), PAGE)

    def test_entry_limited_and_cancelled_scans_keep_prior_observations(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            for n in range(8):
                (root / f"poster-{n}.png").write_bytes(b"a")
            result = folder_health(folder_path(temp), adapter(), max_entries=5)
            self.assertEqual(result["state"], "truncated")
            self.assertEqual(result["scan_counts"][:4], (1, 0, 5, 5))
            self.assertEqual(len(result["art_rows"]), 4)
            self.assertEqual(result["warnings"][0][1], "limit")
            (root / "Subdir").mkdir()
            io = adapter()
            real_inspect = io.inspect
            cancelled = False

            def inspect(path, *args, **kwargs):
                nonlocal cancelled
                if path.parts[-1] == "Subdir":
                    cancelled = True
                return real_inspect(path, *args, **kwargs)

            io.inspect = inspect
            result = folder_health(folder_path(temp), io, cancelled=lambda: cancelled)
            self.assertEqual(result["state"], "cancelled")
            self.assertEqual(len(result["art_rows"]), 8)
            self.assertEqual(result["scan_counts"][:2], (2, 1))

    def test_preview_uses_private_copy_and_rejects_changed_file_and_oversized_image(self):
        valid = base64.b64decode(
            "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMB/axjjJkAAAAASUVORK5CYII="
        )
        with TemporaryDirectory() as temp:
            root = Path(temp)
            image = root / "poster.png"
            image.write_bytes(valid)
            large = root / "large.jpg"
            # A valid-sized header segment, but dimensions exceed the decoder budget.
            large.write_bytes(bytes.fromhex("ffd8ffc00008081000100101ffd9"))
            io = adapter()
            result = folder_health(folder_path(temp), io)
            by_name = {row.name: row for row in result["art_rows"]}
            preview = Preview(io)
            try:
                cached = Path(preview.load(by_name["poster.png"]))
                self.assertEqual(cached.read_bytes(), valid)
                self.assertNotIn("poster", str(cached))
                self.assertNotEqual(cached.parent, root)
                self.assertIsNone(preview.load(by_name["large.jpg"]))
                self.assertFalse(cached.exists())
                image.unlink()
                image.symlink_to(large)
                self.assertIsNone(preview.load(by_name["poster.png"]))
            finally:
                preview.close()
            self.assertFalse(cached.parent.exists())


class ArtworkBrowserLabels(unittest.TestCase):
    def test_generic_names_include_parent_without_using_the_raw_path(self):
        from types import SimpleNamespace
        from health_artwork import artwork_label
        for shown, expected in [
            ("/library/Film One/poster.png", "poster.png · Film One"),
            (r"C:\Movies\Film Two\poster.png", "poster.png · Film Two"),
            ("smb://nas/library/Film Three/poster.png", "poster.png · Film Three"),
        ]:
            with self.subTest(shown=shown):
                row = SimpleNamespace(name="poster.png", label=shown, path="smb://name:secret@nas/")
                self.assertEqual(artwork_label(row), expected)
