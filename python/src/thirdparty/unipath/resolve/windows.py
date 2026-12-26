"""Map Win32 volume and disk facts to unipath elements (Go: probe/windows/logic.go).

Platform independent, so tests run it anywhere. The API calls that gather the facts
are in windows_api.py."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Tuple

from thirdparty.unipath import registry
from thirdparty.unipath.model import Element, ElementType
from thirdparty.unipath.partition import gpt
from thirdparty.unipath.resolve.common import ResolveResult, with_gap

# Win32 constants the logic needs.
DRIVE_REMOTE = 4
DRIVE_CDROM = 5
STYLE_MBR = 0
STYLE_GPT = 1


@dataclass
class DiskInfo:
    """What the storage IOCTLs report about the disk under a volume."""

    bus_type: int = 0
    vendor: str = ""
    product: str = ""
    serial: str = ""
    partition_style: int = 0  # 0 MBR, 1 GPT, 2 RAW
    has_partition: bool = False
    partition_number: int = 0
    gpt_id: bytes = b"\0" * 16  # partition GUID (GPT), on-disk byte order
    mbr_signature: int = 0
    extents: int = 0  # number of disk extents the volume spans


@dataclass
class VolumeInfo:
    """Everything gathered about the volume holding a path."""

    final_path: str  # GetFinalPathNameByHandle result: \\?\C:\Users\a or \\?\UNC\host\share\x
    mount_point: str = ""  # GetVolumePathName result, e.g. C:\
    fs_name: str = ""  # NTFS, FAT32, ...
    label: str = ""  # volume label
    drive_type: int = 0
    disk: Optional[DiskInfo] = None  # None when the disk could not be queried
    disk_error: str = ""  # why disk is None, for diagnostics


def strip_prefix(path: str) -> str:
    """Remove the \\\\?\\ (or \\\\.\\) device prefix."""
    for prefix in ("\\\\?\\", "\\\\.\\"):
        if path.startswith(prefix):
            return path[len(prefix) :]
    return path


def parse_unc(path: str) -> Optional[Tuple[str, str, str]]:
    """Split \\\\?\\UNC\\host\\share\\rest (or \\\\host\\share\\rest) into (host, share, rest)."""
    stripped = strip_prefix(path)
    if len(stripped) >= 4 and stripped[:4].lower() == "unc\\":
        stripped = stripped[4:]
    elif path.startswith("\\\\") and not path.startswith("\\\\?\\") and not path.startswith("\\\\.\\"):
        stripped = path[2:]
    else:
        return None
    parts = stripped.split("\\", 2)
    if len(parts) < 2 or not parts[0] or not parts[1]:
        return None
    return parts[0], parts[1], parts[2] if len(parts) == 3 else ""


def ns_path(final_path: str, mount_point: str) -> str:
    """The path inside the volume: the part of final_path below mount_point, with '\\'
    turned into '/' and no leading slash. The drive letter is dropped. NTFS stream
    syntax (name:stream) stays in the path."""
    full, mount = strip_prefix(final_path), strip_prefix(mount_point)
    if len(full) >= len(mount) and full[: len(mount)].lower() == mount.lower():
        full = full[len(mount) :]
    elif len(full) >= 2 and full[1] == ":":  # fall back to dropping the drive letter
        full = full[2:]
    return full.strip("\\").replace("\\", "/")


def bus_driver(bus: int) -> Tuple[str, bool]:
    """Map STORAGE_BUS_TYPE to a root-device driver."""
    if bus in (0x01, 0x0A):  # SCSI, SAS
        return "scsi", True
    if bus in (0x03, 0x0B, 0x02):  # ATA, SATA, ATAPI
        return "sata", True
    if bus == 0x07:
        return "usb", True
    if bus in (0x0C, 0x0D):  # SD, MMC
        return "mmc", True
    if bus == 0x11:
        return "nvme", True
    return "disk", False


def build(res: ResolveResult, volume: VolumeInfo) -> None:
    """Append the elements for a volume to res: a native smb element, or the dev chain plus the ns element."""
    unc = parse_unc(volume.final_path)
    if unc is not None:
        host, share, rest = unc
        name = share + ("/" + rest.replace("\\", "/") if rest else "")
        res.elements.append(Element(ElementType.NS, "smb", native=True, authority=host.lower(), name=name))
        return

    driver, known = registry.ns_for_windows_fs(volume.fs_name)
    if not known:
        res.warn('file system "%s" is not in the registry' % volume.fs_name)
    ns = Element(ElementType.NS, driver, name=ns_path(volume.final_path, volume.mount_point))

    if volume.drive_type == DRIVE_CDROM:
        element = Element(ElementType.DEV, "dvdrom")
        if volume.label:
            element = element.with_filter("hint.volume_id", volume.label, "volume")
        res.elements.append(element)
    elif volume.drive_type == DRIVE_REMOTE:
        res.warn("remote drive %s is not a UNC path unipath understands" % volume.mount_point)
        res.partial = True
    elif volume.disk is None:
        res.warn("cannot query the disk under %s: %s" % (volume.mount_point, volume.disk_error))
        res.partial = True
    else:
        _append_disk(res, volume.disk)
    res.elements.append(ns)


def _append_disk(res: ResolveResult, disk: DiskInfo) -> None:
    driver, known = bus_driver(disk.bus_type)
    if not known:
        res.warn('storage bus type 0x%x is unknown, using the generic driver "%s"' % (disk.bus_type, driver))
    root = Element(ElementType.DEV, driver)
    if disk.product.strip():
        root = root.with_filter("hint.model", disk.product.strip(), "ioctl")
    if disk.serial.strip():
        root = root.with_filter("hint.serial", disk.serial.strip(), "ioctl")
    res.elements.append(root)

    if disk.extents > 1:
        res.warn("volume spans %d disk extents; the chain follows only the first" % disk.extents)
        res.partial = True
    if disk.has_partition:  # else the file system is directly on the disk
        _append_partition(res, disk)
    if disk.extents > 1:
        res.elements = with_gap(res.elements)


def _append_partition(res: ResolveResult, disk: DiskInfo) -> None:
    if disk.partition_style == STYLE_GPT:
        element = Element(ElementType.DEV, "gpt")
        element = element.with_filter("id.guid", gpt.guid_string(disk.gpt_id), "ioctl")
        res.elements.append(element.with_filter("id.index", disk.partition_number, "ioctl"))
    elif disk.partition_style == STYLE_MBR:
        element = Element(ElementType.DEV, "mbr").with_filter("id.index", disk.partition_number, "ioctl")
        res.elements.append(element.with_filter("hint.signature", "%08x" % disk.mbr_signature, "ioctl"))
    else:
        res.warn("partition style %d is not supported" % disk.partition_style)
        res.partial = True
        res.elements = with_gap(res.elements)
