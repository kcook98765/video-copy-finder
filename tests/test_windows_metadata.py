"""Exercise Win32 ABI and access flags with a mock kernel and no Windows handles."""
import ctypes
import stat
import unittest
from unittest.mock import patch

import windows_inspection
import windows_metadata as native
from folder_inspection import InspectionError


class Kernel:
    def __init__(self, *, file_id=b"\x10" + b"\0" * 14 + b"\xfe", volume=(1 << 54) + 7):
        self.file_id, self.volume = file_id, volume
        self.attributes = stat.FILE_ATTRIBUTE_ARCHIVE
        self.tag = 0
        self.directory = False
        self.delete_pending = False
        self.failure = None
        self.handle = 0x1234
        self.opens, self.queries, self.closes = [], [], []
        self.file_type = 1

    def CreateFileW(self, *args):
        self.opens.append(args)
        return self.handle

    def GetFileType(self, handle):
        if handle != self.handle:
            raise AssertionError("unexpected handle")
        return self.file_type

    def GetFileInformationByHandleEx(self, handle, info, pointer, size):
        if handle != self.handle:
            raise AssertionError("metadata queries must use the original handle")
        self.queries.append((info, size))
        if info == self.failure:
            return 0
        structure, expected_size = {
            9: (native._FileAttributeTagInfo, 8),
            0: (native._FileBasicInfo, 40),
            1: (native._FileStandardInfo, 24),
            18: (native._FileIdInfo, 24),
        }[info]
        if size != expected_size:
            raise AssertionError(f"unexpected ABI size for {info}: {size}")
        output = ctypes.cast(pointer, ctypes.POINTER(structure)).contents
        if info == 9:
            output.attributes, output.tag = self.attributes, self.tag
        elif info == 0:
            output.attributes = self.attributes
            output.creation = native._FILETIME_UNIX_EPOCH + 1
            output.write = native._FILETIME_UNIX_EPOCH + 2
            output.change = native._FILETIME_UNIX_EPOCH + 3
        elif info == 1:
            output.size = 8192
            output.directory = self.directory
            output.delete_pending = self.delete_pending
        else:
            output.volume = self.volume
            output.file_id[:] = self.file_id
        return 1

    def CloseHandle(self, handle):
        self.closes.append(handle)
        return 1


class WindowsMetadata(unittest.TestCase):
    def stamp(self, fake, path=r"C:\Films\Beacon.mp4"):
        with patch.object(native, "_kernel32", return_value=fake):
            return windows_inspection._read_metadata(path)

    def test_attribute_only_access_and_lossless_128_bit_file_id(self):
        fake = Kernel()
        self.assertEqual(self.stamp(fake), (8192, fake.volume, fake.file_id, stat.S_IFREG,
                                          stat.FILE_ATTRIBUTE_ARCHIVE, 200, 300, 100))
        self.assertEqual(fake.opens, [(r"C:\Films\Beacon.mp4", 0x80, 7, None, 3, 0x02200000, None)])
        self.assertEqual(fake.queries, [(9, 8), (0, 40), (1, 24), (18, 24)])
        self.assertEqual(fake.closes, [fake.handle])
        other = Kernel(file_id=fake.file_id[:8] + b"\0" * 7 + b"\xfd")
        self.assertNotEqual(self.stamp(fake)[2], self.stamp(other)[2])

    def test_directory_metadata_and_pending_deletion(self):
        fake = Kernel()
        fake.attributes, fake.directory = stat.FILE_ATTRIBUTE_DIRECTORY, True
        self.assertEqual(self.stamp(fake, "C:\\")[3], stat.S_IFDIR)
        fake.delete_pending = True
        with self.assertRaisesRegex(InspectionError, "^changed$"):
            self.stamp(fake)
        self.assertEqual(fake.closes, [fake.handle, fake.handle])

    def test_reparse_tag_offline_or_special_handle_stops_before_identity(self):
        for attributes, tag, file_type in ((stat.FILE_ATTRIBUTE_REPARSE_POINT, 0xA000000C, 1),
                                           (stat.FILE_ATTRIBUTE_NORMAL, 0xA0000003, 1),
                                           (stat.FILE_ATTRIBUTE_OFFLINE, 0, 1),
                                           (stat.FILE_ATTRIBUTE_NORMAL, 0, 3)):
            with self.subTest(attributes=attributes, tag=tag, file_type=file_type):
                fake = Kernel()
                fake.attributes, fake.tag, fake.file_type = attributes, tag, file_type
                with self.assertRaisesRegex(InspectionError, "^windows_unsafe$"):
                    self.stamp(fake)
                self.assertNotIn((18, 24), fake.queries)
                self.assertEqual(fake.closes, [fake.handle])

    def test_unavailable_identity_never_falls_back_and_closes_handle(self):
        fake = Kernel()
        fake.failure = 18
        with self.assertRaisesRegex(InspectionError, "^windows_identity$"):
            self.stamp(fake)
        self.assertEqual(fake.closes, [fake.handle])

    def test_unsuccessful_open_does_not_use_or_close_invalid_handle(self):
        fake = Kernel()
        fake.handle = ctypes.c_void_p(-1).value
        with self.assertRaisesRegex(InspectionError, "^unavailable$"):
            self.stamp(fake)
        self.assertEqual((fake.closes, fake.queries), ([], []))

    def test_missing_windows_binding_is_reported(self):
        with patch.dict("sys.modules", {"windows_metadata": None}):
            with self.assertRaisesRegex(InspectionError, "^windows_handle$"):
                windows_inspection._read_metadata(r"C:\Media")
