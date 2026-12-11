"""Win32 file metadata for the manual Windows folder checks."""
import ctypes
import stat
from functools import lru_cache

from folder_inspection import InspectionError

_READ_ATTRIBUTES = 0x0080
_SHARE_ALL = 0x0007
_OPEN_EXISTING = 3
_BACKUP_SEMANTICS = 0x02000000
_OPEN_REPARSE_POINT = 0x00200000
_INVALID_HANDLE = ctypes.c_void_p(-1).value
_DISK = 1
_FILETIME_UNIX_EPOCH = 116444736000000000  # 100-nanosecond ticks


class _FileAttributeTagInfo(ctypes.Structure):
    _fields_ = [("attributes", ctypes.c_uint32), ("tag", ctypes.c_uint32)]


class _FileBasicInfo(ctypes.Structure):
    _fields_ = [("creation", ctypes.c_int64), ("access", ctypes.c_int64), ("write", ctypes.c_int64),
                ("change", ctypes.c_int64), ("attributes", ctypes.c_uint32)]


class _FileStandardInfo(ctypes.Structure):
    _fields_ = [("allocated", ctypes.c_int64), ("size", ctypes.c_int64), ("links", ctypes.c_uint32),
                ("delete_pending", ctypes.c_uint8), ("directory", ctypes.c_uint8)]


class _FileIdInfo(ctypes.Structure):
    _fields_ = [("volume", ctypes.c_uint64), ("file_id", ctypes.c_uint8 * 16)]


@lru_cache(maxsize=1)
def _kernel32():
    try:
        api = ctypes.WinDLL("kernel32", use_last_error=True)
        handle, dword, bool32 = ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int32
        api.CreateFileW.argtypes = (ctypes.c_wchar_p, dword, dword, ctypes.c_void_p, dword, dword, handle)
        api.CreateFileW.restype = handle
        api.GetFileInformationByHandleEx.argtypes = (handle, ctypes.c_int32, ctypes.c_void_p, dword)
        api.GetFileInformationByHandleEx.restype = bool32
        api.GetFileType.argtypes = (handle,)
        api.GetFileType.restype = dword
        api.CloseHandle.argtypes = (handle,)
        api.CloseHandle.restype = bool32
        return api
    except (AttributeError, OSError):
        raise InspectionError("windows_handle") from None


def _query(api, handle, info_class, structure, reason="unavailable"):
    result = structure()
    if not api.GetFileInformationByHandleEx(handle, info_class, ctypes.byref(result), ctypes.sizeof(result)):
        raise InspectionError(reason)
    return result


def _unix_ns(ticks):
    return (ticks - _FILETIME_UNIX_EPOCH) * 100


def read_stamp(path, checked_mode):
    """Use one attribute-only handle for type, timestamps, size and the full identity."""
    api = _kernel32()
    handle = api.CreateFileW(path, _READ_ATTRIBUTES, _SHARE_ALL, None, _OPEN_EXISTING,
                             _BACKUP_SEMANTICS | _OPEN_REPARSE_POINT, None)
    if handle in (None, 0, _INVALID_HANDLE):
        raise InspectionError("unavailable")
    try:
        if api.GetFileType(handle) != _DISK:
            raise InspectionError("windows_unsafe")
        # FILE_INFO_BY_HANDLE_CLASS values from minwinbase.h.
        tag = _query(api, handle, 9, _FileAttributeTagInfo)
        mode = checked_mode(tag.attributes, tag.tag)
        basic = _query(api, handle, 0, _FileBasicInfo)
        standard = _query(api, handle, 1, _FileStandardInfo)
        if basic.attributes != tag.attributes or standard.delete_pending:
            raise InspectionError("changed")
        if standard.directory != int(mode == stat.S_IFDIR) or standard.size < 0:
            raise InspectionError("windows_metadata")
        identity = _query(api, handle, 18, _FileIdInfo, "windows_identity")
        return (standard.size, identity.volume, bytes(identity.file_id), mode, tag.attributes,
                _unix_ns(basic.write), _unix_ns(basic.change), _unix_ns(basic.creation))
    finally:
        if not api.CloseHandle(handle):
            raise InspectionError("unavailable")
