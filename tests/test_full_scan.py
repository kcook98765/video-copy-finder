from contextlib import contextmanager
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
import importlib
import unittest

from full_scan import BLOCK, _extras_folder, scan_files
from paths import display_path


class VirtualIO:
    def __init__(self, files):
        self.files = files
        self.opens = []
        self.unavailable = set()
        self.changed = set()

    def listdir(self, path, *, limit=None, check=lambda: None):
        if path in self.unavailable:
            raise OSError("unavailable")
        return [], list(self.files)

    def signature(self, path):
        return len(self.files[path]), path in self.changed

    @contextmanager
    def open(self, path):
        self.opens.append(path)
        yield BytesIO(self.files[path])


class FullScan(unittest.TestCase):
    def test_confirms_bytes_and_ignores_unique_sizes(self):
        io = VirtualIO({"a.mkv": b"alpha", "b.mp4": b"alpha",
                        "c.mkv": b"gamma", "d.mkv": b"uniquely-sized",
                        "poster.jpg": b"alpha"})
        r = scan_files(["root"], io)
        self.assertEqual((r["state"], r["found"], r["hashed"]), ("complete", 4, 3))
        self.assertEqual([g["paths"] for g in r["groups"]], [["a.mkv", "b.mp4"]])
        self.assertNotIn("d.mkv",io.opens); self.assertNotIn("poster.jpg",io.opens)

    def test_iso_images_are_compared_as_whole_files_without_opening_members(self):
        io = VirtualIO({"Classics/disc.ISO": b"image", "Drama/copy.iso": b"image",
                        "Classics/other.iso": b"remix"})
        r = scan_files(["root"], io)
        self.assertEqual((r["found"], r["hashed"]), (3, 3))
        self.assertEqual([g["paths"] for g in r["groups"]],
                         [["Classics/disc.ISO", "Drama/copy.iso"]])

    def test_credentials_and_signed_query_are_not_reported(self):
        io = VirtualIO({"smb://someone:secret@nas/share/a.mkv":b"abc",
                        "smb://someone:secret@nas/share/b.mkv":b"abc"})
        r = scan_files(["root"], io)
        self.assertEqual(r["groups"][0]["paths"], ["smb://nas/share/a.mkv", "smb://nas/share/b.mkv"])
        self.assertEqual(display_path("https://u:p@nas/a?token=secret#test"),"https://nas/a")

    def test_missing_source_stays_partial(self):
        io = VirtualIO({})
        io.unavailable.add("root")
        r = scan_files(["root"],io)
        self.assertEqual((r["state"], r["warning_count"]),("partial",1))
        self.assertEqual(r["warnings"],[("root","unavailable_folder")])

    def test_changed_candidate_cannot_match(self):
        io = VirtualIO({"a.mkv": b"abc", "b.mkv": b"abc"})
        original = io.signature
        def sig(path):
            if path in io.opens:
                io.changed.add(path)
            return original(path)
        io.signature = sig
        r = scan_files(["root"],io)
        self.assertEqual(r["groups"],[])
        self.assertEqual(r["state"],"partial")
        self.assertEqual(r["warnings"], [("a.mkv", "changed_file"), ("b.mkv", "changed_file")])

    def test_candidate_changed_after_hash_does_not_appear_in_group(self):
        io = VirtualIO({"a.mkv": b"abc", "b.mkv": b"abc", "c.mp4": b"abc",
                        "d.mkv": b"four", "e.mkv": b"four"})
        original_open = io.open

        @contextmanager
        def read(path):
            if path == "e.mkv":
                io.files["a.mkv"] = b"xyz"
                io.changed.add("a.mkv")
            with original_open(path) as reader:
                yield reader

        io.open = read
        review = {}
        result = scan_files(["root"], io, review_signatures=review)
        self.assertEqual(result["state"], "partial")
        self.assertEqual([g["paths"] for g in result["groups"]],
                         [["d.mkv", "e.mkv"], ["b.mkv", "c.mp4"]])
        self.assertEqual(result["warnings"], [("a.mkv", "changed_file")])
        self.assertNotIn("a.mkv", review)

    def test_read_failure_and_mismatched_byte_count_stay_distinct(self):
        io = VirtualIO({"good.mkv": b"abc", "missing.mkv": b"abc", "short.mkv": b"abc"})

        @contextmanager
        def read(path):
            if path == "missing.mkv":
                raise OSError("cannot open candidate")
            yield BytesIO(b"ab" if path == "short.mkv" else io.files[path])

        io.open = read
        r = scan_files(["root"], io)
        self.assertEqual((r["state"], r["hashed"], r["groups"]), ("partial", 1, []))
        self.assertEqual(r["warnings"], [("missing.mkv", "read_failed"),
                                         ("short.mkv", "unverified_read")])

    def test_cancel_and_entry_limit(self):
        io = VirtualIO({"a.mkv":b"abc","b.mkv":b"abc"})
        self.assertEqual(scan_files(["root"],io, cancelled=lambda:True)["state"],"cancelled")
        self.assertEqual(scan_files(["root"],io,max_entries=1)["state"],"partial")

    def test_read_only_local_folder_and_symlink_exclusion(self):
        with patch.dict("sys.modules", {"xbmcvfs":SimpleNamespace()}):
            import sys
            sys.modules.pop("kodi_io",None)
            mod=importlib.import_module("kodi_io")
            with TemporaryDirectory() as d:
                p=Path(d); (p/"one.mkv").write_bytes(b"same"); (p/"two.mkv").write_bytes(b"same")
                (p/"alias.mkv").symlink_to(p/"one.mkv")
                before={f.name:f.read_bytes() for f in p.iterdir()}
                r=scan_files([d],mod.KodiIO())
                self.assertEqual(r["found"],2);self.assertEqual(len(r["groups"]),1)
                self.assertEqual(before,{f.name:f.read_bytes() for f in p.iterdir()})
            sys.modules.pop("kodi_io",None)

    def test_vfs_smb_reads_and_does_not_rename(self):
        class File:
            def __init__(self,p): self.buffer=BytesIO(b"abc")
            def readBytes(self,n):return bytearray(self.buffer.read(n))
            def close(self): self.buffer.close()
        fake=SimpleNamespace(exists=lambda p:True, listdir=lambda p:([],["a.mkv","b.mkv"]),
            File=File,Stat=lambda p:SimpleNamespace(st_size=lambda:3,st_mtime=lambda:1,st_ctime=lambda:1))
        with patch.dict("sys.modules", {"xbmcvfs":fake}):
            import sys
            sys.modules.pop("kodi_io",None)
            mod=importlib.import_module("kodi_io")
            r=scan_files(["smb://u:p@nas/video/"],mod.KodiIO())
            self.assertEqual(r["groups"][0]["paths"],["smb://nas/video/a.mkv","smb://nas/video/b.mkv"])
            sys.modules.pop("kodi_io",None)

    def test_cancel_during_hash_is_not_a_read_error(self):
        io = VirtualIO({"a.mkv":b"abc","b.mkv":b"abc"})
        r=scan_files(["root"],io,cancelled=lambda:bool(io.opens))
        self.assertEqual(r["state"],"cancelled")
        self.assertEqual(r["warning_count"],0)
        self.assertEqual(r["groups"],[])

    def test_cancel_at_end_of_last_candidate_read(self):
        payload = b"x" * (BLOCK + 17)
        io = VirtualIO({"a.mkv": payload, "b.mkv": payload})
        stop = False
        requests = []

        @contextmanager
        def read(path):
            class Reader(BytesIO):
                def read(self, count):
                    nonlocal stop
                    requests.append(count)
                    data = super().read(count)
                    if path == "b.mkv" and not data:
                        stop = True
                    return data

            with Reader(payload) as f:
                yield f

        io.open = read
        r = scan_files(["root"], io, cancelled=lambda: stop)
        self.assertEqual((r["state"], r["hashed"], r["warnings"], r["groups"]),
                         ("cancelled", 1, [], []))
        self.assertEqual(requests, [BLOCK] * 6)

    def test_oversized_listing_is_rejected_before_sorting_or_queueing(self):
        io = VirtualIO({"a.mkv": b"abc", "b.mkv": b"abc"})
        r = scan_files(["root"], io, max_entries=2)
        self.assertEqual((r["state"], r["found"], r["warnings"]),
                         ("partial", 0, [("root", "entry_limit")]))

    def test_depth_limit_does_not_visit_deeper_directories(self):
        io = VirtualIO({})
        visited = []

        def listdir(path, **kwargs):
            visited.append(path)
            return [path + "/child"], []

        io.listdir = listdir
        r = scan_files(["root"], io, max_depth=1)
        self.assertEqual(visited, ["root", "root/child"])
        self.assertEqual(r["warnings"], [("root/child/child", "depth_limit")])

    def test_copies_across_genres_ignore_artwork_and_renamed_extension(self):
        with patch.dict("sys.modules", {"xbmcvfs":SimpleNamespace()}):
            import sys
            sys.modules.pop("kodi_io",None)
            mod=importlib.import_module("kodi_io")
            with TemporaryDirectory() as d:
                root=Path(d)
                a=root/"Action"; b=root/"Classics"
                a.mkdir(); b.mkdir()
                (a/"Unsorted title.avi").write_bytes(b"video")
                (b/"Better title.mkv").write_bytes(b"video")
                (b/"Other movie.avi").write_bytes(b"other")
                (a/"poster.jpg").write_bytes(b"video")
                (b/"poster.jpg").write_bytes(b"cover")
                r=scan_files([str(root)],mod.KodiIO())
                self.assertEqual(r["state"],"complete")
                self.assertEqual((r["found"],r["hashed"],len(r["groups"])),(3,3,1))
                self.assertEqual(set(r["groups"][0]["paths"]),
                                 {str(a/"Unsorted title.avi"),str(b/"Better title.mkv")})
            sys.modules.pop("kodi_io",None)

    def test_skips_only_named_extras_subfolders_and_allows_explicit_source(self):
        for root, extra in (("/media", "EXTRAS"), ("smb://nas/share", "%45xtras"),
                            ("nfs://nas/export", "extras")):
            with self.subTest(root=root):
                a, b, e, other = (root + "/" + name for name in
                                   ("Classics", "Drama", extra, "Extras Collection"))
                files = {a + "/Movie.mkv": b"same", b + "/Copy.mkv": b"same",
                         e + "/Deleted scene.mkv": b"same", other + "/Feature.mkv": b"keep"}
                io = VirtualIO(files)
                visited = []
                def listdir(path, **kwargs):
                    visited.append(path)
                    if path == root:
                        return [a, b, e, other], []
                    return [], [f for f in files if f.rsplit("/", 1)[0] == path]
                io.listdir = listdir
                default = scan_files([root], io)
                self.assertEqual(default["extras_skipped"], 0)
                self.assertEqual(len(default["groups"][0]["paths"]), 3)
                visited.clear()
                restricted = scan_files([root], io, skip_extras=True)
                self.assertEqual((restricted["state"], restricted["extras_skipped"],
                                  restricted["found"]), ("complete", 1, 3))
                self.assertNotIn(e, visited)
                self.assertIn(other, visited)
                self.assertEqual(set(restricted["groups"][0]["paths"]),
                                 {a + "/Movie.mkv", b + "/Copy.mkv"})
                chosen = scan_files([root, e], io, skip_extras=True)
                self.assertEqual(chosen["extras_skipped"], 0)
                self.assertEqual(len(chosen["groups"][0]["paths"]), 3)

    def test_extras_name_interprets_separators_by_source_type(self):
        self.assertTrue(_extras_folder(r"C:\Movies\Extras"))
        self.assertTrue(_extras_folder(r"\\nas\share\Extras"))
        self.assertTrue(_extras_folder("smb://nas/share/%45xtras/"))
        self.assertFalse(_extras_folder(r"/movies/feature\extras"))
        self.assertFalse(_extras_folder("nfs://nas/export/feature%2Fextras"))
