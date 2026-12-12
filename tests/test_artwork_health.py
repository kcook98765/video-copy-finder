"""Bounded, metadata-only Folder Health artwork inspection and menus."""
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from folder_inspection import BYTES_PER_MB, TOP, artwork_over, folder_health, folder_path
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

    def test_back_reuses_scan_and_preserves_menu_focus(self):
        with TemporaryDirectory() as temp:
            (Path(temp) / "small.png").write_bytes(b"small")
            choices = iter([1, 0, 6, 6, -1, 0, -1])
            numeric_values = iter(["", "2"])
            selected, shown = [], []

            def select(title, labels, preselect):
                selected.append((labels, preselect))
                return next(choices)

            dialog = SimpleNamespace(select=select, yesno=lambda *_: False,
                                     numeric=lambda *_: next(numeric_values),
                                     textviewer=lambda _title, text, **_kw: shown.append(text))
            formats = {32170: "{} files {}", 32180: "limit {}", 32173: "top {}",
                       32174: "top {}", 32175: "top {}", 32282: "Over {:,} MB",
                       32285: "{} shown of {} observed", 32287: "Artwork {:.2f} MB ({:,} bytes)",
                       32290: "{:.2f} MB ({:,} bytes) of {:,} bytes: {}"}
            progress = lambda: SimpleNamespace(create=lambda *_: None, iscanceled=lambda: False,
                                               update=lambda *_: None, close=lambda: None)
            review = ReadOnlyReview(dialog, lambda key: formats.get(key, str(key)), None,
                                    progress, adapter(), lambda: ())
            with patch.object(review, "_choose_folder", return_value=folder_path(temp)), \
                 patch("review_ui.folder_health", wraps=folder_health) as scan:
                review.health()
            scan.assert_called_once()
        self.assertEqual([focus for _, focus in selected], [0, 0, 0, 6, 6, 1, 0])
        self.assertEqual(len(shown), 3)
        self.assertIn("Over 1 MB\n0 shown of 0 observed", shown[0])
        self.assertIn("Over 2 MB", shown[1])
        self.assertIn("Artwork 0.00 MB (5 bytes)", shown[2])
