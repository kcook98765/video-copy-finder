"""Bounded Folder Health filtering and local-only artwork preview staging."""
import ntpath
import os
import tempfile
import zlib

from folder_inspection import BYTES_PER_MB
from paths import plain

PAGE = 60
IMAGE_BYTES = 12 * 1024 * 1024
DIMENSION = 4096
PIXELS = 12_000_000


def _dimensions(data, ext):
    if ext == ".png":
        if (len(data) < 33 or data[:16] != b"\x89PNG\r\n\x1a\n\0\0\0\rIHDR"
                or zlib.crc32(data[12:29]) != int.from_bytes(data[29:33], "big")):
            return 0, 0
        pos, seen_data = 33, False
        for _ in range(4096):
            if pos + 12 > len(data):
                break
            length = int.from_bytes(data[pos:pos+4], "big")
            kind = data[pos+4:pos+8]
            pos += 12 + length
            if pos > len(data) or kind in (b"acTL", b"fcTL", b"fdAT", b"IHDR"):
                break
            if kind == b"IDAT":
                seen_data = True
            if kind == b"IEND":
                if seen_data and not length and pos == len(data):
                    return int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big")
                break
        return 0, 0
    if data[:2] != b"\xff\xd8":
        return 0, 0
    pos = 2
    while pos + 4 < min(len(data), 256 * 1024):
        if data[pos] != 255:
            break
        while pos < min(len(data), 256 * 1024) and data[pos] == 255:
            pos += 1
        if pos + 2 >= len(data):
            break
        marker = data[pos]
        length = int.from_bytes(data[pos + 1:pos + 3], "big")
        if marker in (0, 1, 216, 217, 218) or length < 2 or pos + 1 + length > len(data):
            break
        if marker in (192, 193, 194, 195, 197, 198, 199, 201, 202, 203, 205, 206, 207):
            if length < 8:
                break
            return int.from_bytes(data[pos+6:pos+8], "big"), int.from_bytes(data[pos+4:pos+6], "big")
        pos += 1 + length
    return 0, 0


class Preview:
    """One validated temporary image at a time. Never give Kodi an original path."""
    def __init__(self, io):
        self.io = io
        self.directory = None
        self.file = None

    def clear(self):
        if self.file is not None:
            try:
                os.unlink(self.file)
            except OSError:
                pass  # Directory cleanup retries at close.
            self.file = None

    def close(self):
        self.clear()
        if self.directory is not None:
            try:
                self.directory.cleanup()
            except OSError:
                pass
            self.directory = None

    def load(self, row):
        self.clear()
        if row.path.remote or row.path.windows or not row.ancestry:
            return None
        ext = os.path.splitext(row.name)[1].lower()
        if ext not in (".png", ".jpg", ".jpeg") or not 0 < row.size <= IMAGE_BYTES:
            return None
        try:
            data = self.io.read_health_artwork(row, IMAGE_BYTES)
            if len(data) != row.size:
                return None
            width, height = _dimensions(data, ext)
            if not (0 < width <= DIMENSION and 0 < height <= DIMENSION and width * height <= PIXELS):
                return None
            if self.directory is None:
                self.directory = tempfile.TemporaryDirectory(prefix="vcf-preview-")
            with tempfile.NamedTemporaryFile(dir=self.directory.name, suffix=ext, delete=False) as handle:
                self.file = handle.name
                handle.write(data)
            return self.file
        except (AttributeError, OSError, ValueError, RuntimeError):
            self.clear()
            return None


def matching(rows, minimum_mb):
    if minimum_mb is None:
        return rows
    threshold = minimum_mb * BYTES_PER_MB
    return tuple(row for row in rows if row.size > threshold)


def artwork_label(row):
    """Disambiguate generic poster names using the already-redacted display path."""
    folder = plain(ntpath.basename(ntpath.dirname(row.label)))
    name = plain(row.name)
    return f"{name} · {folder}" if folder else name
