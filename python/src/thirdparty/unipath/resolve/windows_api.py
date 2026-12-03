"""The Win32 calls behind the Windows prober, through ctypes (Go: winapi_windows.go).

Imported only on Windows. Like the Go version it is written against the Win32
documentation and has not been run on real hardware here. IOCTL answers are decoded
with explicit little-endian struct formats, never by overlaying ctypes.Structure on
kernel layouts."""

from __future__ import annotations

import ctypes
import os
import struct
from ctypes import wintypes
from typing import Optional, Tuple

from thirdparty.unipath.resolve import windows
from thirdparty.unipath.resolve.common import Facts, ResolveOptions, ResolveResult, finish

IOCTL_VOLUME_GET_VOLUME_DISK_EXTENTS = 0x00560000
IOCTL_STORAGE_QUERY_PROPERTY = 0x002D1400
IOCTL_DISK_GET_DRIVE_LAYOUT_EX = 0x00070050

FILE_SHARE_ALL = 0x7  # read | write | delete
OPEN_EXISTING = 3
FILE_FLAG_BACKUP_SEMANTICS = 0x02000000
FILE_FLAG_OPEN_REPARSE_POINT = 0x00200000
FILE_ATTRIBUTE_DIRECTORY = 0x10
FILE_ATTRIBUTE_REPARSE_POINT = 0x400
VOLUME_NAME_DOS = 0x0
ERROR_INSUFFICIENT_BUFFER = 122
ERROR_MORE_DATA = 234
_FILETIME_TO_UNIX_100NS = 116444736000000000  # 1601 to 1970 in 100 ns ticks
_INVALID_HANDLE = ctypes.c_void_p(-1).value

_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
_kernel32.CreateFileW.restype = ctypes.c_void_p
_kernel32.CreateFileW.argtypes = [
    wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
    wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
]  # fmt: skip
_kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
_kernel32.GetFileInformationByHandle.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
_kernel32.GetFinalPathNameByHandleW.argtypes = [
    ctypes.c_void_p,
    wintypes.LPWSTR,
    wintypes.DWORD,
    wintypes.DWORD,
]
_kernel32.GetVolumePathNameW.argtypes = [wintypes.LPCWSTR, wintypes.LPWSTR, wintypes.DWORD]
_kernel32.GetDriveTypeW.argtypes = [wintypes.LPCWSTR]
_kernel32.GetVolumeInformationW.argtypes = [
    wintypes.LPCWSTR, wintypes.LPWSTR, wintypes.DWORD, ctypes.c_void_p, ctypes.c_void_p,
    ctypes.c_void_p, wintypes.LPWSTR, wintypes.DWORD,
]  # fmt: skip
_kernel32.GetVolumeNameForVolumeMountPointW.argtypes = [wintypes.LPCWSTR, wintypes.LPWSTR, wintypes.DWORD]
_kernel32.DeviceIoControl.argtypes = [
    ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p,
    wintypes.DWORD, ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p,
]  # fmt: skip


def _last_error() -> OSError:
    return ctypes.WinError(ctypes.get_last_error())


def _open_query(path: str, flags: int) -> int:
    """Open path with no data access: enough for attribute and IOCTL queries."""
    handle = _kernel32.CreateFileW(path, 0, FILE_SHARE_ALL, None, OPEN_EXISTING, flags, None)
    if handle in (None, _INVALID_HANDLE):
        raise _last_error()
    return handle


def _ioctl(handle: int, code: int, data: bytes, out_size: int) -> bytes:
    out = ctypes.create_string_buffer(out_size)
    returned = wintypes.DWORD(0)
    in_buf = ctypes.create_string_buffer(data, len(data)) if data else None
    if not _kernel32.DeviceIoControl(
        handle, code, in_buf, len(data), out, out_size, ctypes.byref(returned), None
    ):
        raise _last_error()
    return out.raw[: returned.value]


def _cstring(buf: bytes, offset: int) -> str:
    if offset == 0 or offset >= len(buf):
        return ""
    end = buf.find(b"\0", offset)
    return buf[offset : len(buf) if end < 0 else end].decode("latin-1")


def _wide_call(function, *args, size: int = 32768) -> str:
    buf = ctypes.create_unicode_buffer(size)
    if not function(*args, buf, size):
        raise _last_error()
    return buf.value


def query_disk(mount_point: str) -> Tuple[Optional[windows.DiskInfo], str]:
    """Find the disk under a volume and read its identity and layout."""
    try:
        volume = _wide_call(_kernel32.GetVolumeNameForVolumeMountPointW, mount_point, size=64).rstrip("\\")
    except OSError as err:
        return None, "GetVolumeNameForVolumeMountPoint: %s" % err
    try:
        volume_handle = _open_query(volume, 0)
    except OSError as err:
        return None, "opening the volume: %s" % err
    try:
        # VOLUME_DISK_EXTENTS: DWORD count, 4 bytes padding, then 24 byte extents
        # {DWORD disk, 4 pad, int64 start, int64 length}.
        try:
            extents = _ioctl(volume_handle, IOCTL_VOLUME_GET_VOLUME_DISK_EXTENTS, b"", 4096)
        except OSError as err:
            return None, "disk extents: %s" % err
        if len(extents) < 32:
            return None, "disk extents: short answer"
        disk = windows.DiskInfo(extents=struct.unpack_from("<I", extents, 0)[0])
        disk_number = struct.unpack_from("<I", extents, 8)[0]
        volume_start = struct.unpack_from("<q", extents, 16)[0]
    finally:
        _kernel32.CloseHandle(volume_handle)

    try:
        drive_handle = _open_query("\\\\.\\PhysicalDrive%d" % disk_number, 0)
    except OSError as err:
        return None, "opening the physical drive: %s" % err
    try:
        # STORAGE_PROPERTY_QUERY{PropertyId 0 = StorageDeviceProperty, QueryType 0, 1 byte + padding}
        try:
            desc = _ioctl(drive_handle, IOCTL_STORAGE_QUERY_PROPERTY, bytes(12), 4096)
        except OSError:
            desc = b""
        if len(desc) >= 32:
            disk.vendor = _cstring(desc, struct.unpack_from("<I", desc, 12)[0])
            disk.product = _cstring(desc, struct.unpack_from("<I", desc, 16)[0])
            disk.serial = _cstring(desc, struct.unpack_from("<I", desc, 24)[0])
            disk.bus_type = struct.unpack_from("<I", desc, 28)[0]

        # DRIVE_LAYOUT_INFORMATION_EX: style, count, 40 byte union, then 144 byte entries.
        size = 1 << 16
        while size <= 1 << 22:
            try:
                layout = _ioctl(drive_handle, IOCTL_DISK_GET_DRIVE_LAYOUT_EX, b"", size)
            except OSError as err:
                if getattr(err, "winerror", None) in (ERROR_INSUFFICIENT_BUFFER, ERROR_MORE_DATA):
                    size *= 4
                    continue
                return disk, ""
            if len(layout) < 48:
                return disk, ""
            disk.partition_style, count = struct.unpack_from("<II", layout, 0)
            if disk.partition_style == windows.STYLE_MBR:
                disk.mbr_signature = struct.unpack_from("<I", layout, 8)[0]
            for i in range(count):
                offset = 48 + 144 * i
                if offset + 144 > len(layout):
                    break
                if struct.unpack_from("<q", layout, offset + 8)[0] != volume_start:
                    continue
                disk.has_partition = True
                disk.partition_number = struct.unpack_from("<I", layout, offset + 24)[0]
                if disk.partition_style == windows.STYLE_GPT:
                    disk.gpt_id = layout[offset + 48 : offset + 64]  # PartitionId inside the GPT union
                break
            return disk, ""
        return disk, ""
    finally:
        _kernel32.CloseHandle(drive_handle)


class WindowsProber:
    """Translates paths on Windows."""

    def __init__(self, options: ResolveOptions) -> None:
        self.options = options

    def probe(self, target: str) -> ResolveResult:
        res = ResolveResult(input=target)
        absolute = os.path.abspath(target)
        flags = FILE_FLAG_BACKUP_SEMANTICS
        if self.options.no_follow:
            flags |= FILE_FLAG_OPEN_REPARSE_POINT
        handle = _open_query(absolute, flags)
        try:
            info = ctypes.create_string_buffer(52)  # BY_HANDLE_FILE_INFORMATION
            if not _kernel32.GetFileInformationByHandle(handle, info):
                raise _last_error()
            (
                attributes,
                _ctime,
                _atime,
                write_time,
                _serial,
                size_high,
                size_low,
                _links,
                index_high,
                index_low,
            ) = struct.unpack("<IQQQIIIIII", info.raw)
            is_dir = bool(attributes & FILE_ATTRIBUTE_DIRECTORY)
            is_reparse = bool(attributes & FILE_ATTRIBUTE_REPARSE_POINT)
            facts = Facts(
                regular=not is_dir and not (self.options.no_follow and is_reparse),
                dir=is_dir,
                size=(size_high << 32) | size_low,
                mtime_ns=(write_time - _FILETIME_TO_UNIX_100NS) * 100,
                inode=(index_high << 32) | index_low,
            )
            res.kind = facts.kind

            buf = ctypes.create_unicode_buffer(32768)
            length = _kernel32.GetFinalPathNameByHandleW(handle, buf, 32768, VOLUME_NAME_DOS)
            if length == 0 or length >= 32768:
                raise OSError("GetFinalPathNameByHandle failed")
            final = buf.value
        finally:
            _kernel32.CloseHandle(handle)
        res.real_path = final[4:] if final.startswith("\\\\?\\") else final

        volume = windows.VolumeInfo(final_path=final)
        try:
            volume.mount_point = _wide_call(_kernel32.GetVolumePathNameW, final, size=1024)
        except OSError as err:
            raise OSError("GetVolumePathName: %s" % err) from None
        volume.drive_type = _kernel32.GetDriveTypeW(volume.mount_point)
        label = ctypes.create_unicode_buffer(261)
        fs_name = ctypes.create_unicode_buffer(261)
        if not _kernel32.GetVolumeInformationW(
            volume.mount_point, label, 261, None, None, None, fs_name, 261
        ):
            res.warn("GetVolumeInformation: %s" % _last_error())
        else:
            volume.label, volume.fs_name = label.value, fs_name.value
        if windows.parse_unc(final) is None and volume.drive_type != windows.DRIVE_CDROM:
            volume.disk, volume.disk_error = query_disk(volume.mount_point)
        windows.build(res, volume)
        finish(res, absolute, facts, self.options)
        return res
