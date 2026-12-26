"""The driver registry (README section 7): the part this package knows.

It holds each driver's types, static filter defaults, alternate-key families
and native timestamp encoding, plus the file-system name maps used by resolve.
More drivers can be added with register_driver() or through the
"thirdparty.unipath.drivers" entry-point group.
"""

from __future__ import annotations

import importlib.metadata
from dataclasses import dataclass
from typing import Callable, Dict, List, Optional, Tuple

UNIX_SECONDS = "unix"
FILETIME = "filetime"  # Windows FILETIME: 100 ns ticks since 1601-01-01 UTC
_FILETIME_EPOCH_OFFSET = 11644473600  # seconds from 1601 to 1970

UNKNOWN = "unknown"  # dev+unknown: a step that is there and cannot be named

ENTRY_POINT_GROUP = "thirdparty.unipath.drivers"


@dataclass(frozen=True)
class Driver:
    type: str  # the output type: dev, dat or ns
    name: str
    input_types: Tuple[str, ...] = ()  # what it may consume; empty means it is a root
    time_encoding: str = UNIX_SECONDS
    defaults: Tuple[Tuple[str, str], ...] = ()  # static filter defaults
    families: Tuple[Tuple[str, ...], ...] = ()  # alternate-key families, primary key first
    native: bool = False  # a native scheme, written without "type+"
    references: Tuple[str, ...] = ()  # id.* keys whose values name another entity (PPARSE-DRAFT.md)

    @property
    def is_root(self) -> bool:
        return not self.input_types

    def default(self, key: str) -> Optional[str]:
        for k, v in self.defaults:
            if k == key:
                return v
        return None

    def primary_key(self, key: str) -> Optional[str]:
        """The primary key of the family that key belongs to, or None."""
        for family in self.families:
            if key in family:
                return family[0]
        return None


_drivers: Dict[Tuple[str, str], Driver] = {}
_plugins_loaded = False


def register_driver(driver: Driver) -> None:
    """Add (or replace) a driver."""
    _drivers[(driver.type, driver.name)] = driver


def encode_time(encoding: str, mtime_ns: int) -> str:
    """Render a modification time (integer nanoseconds since 1970) in a driver's native form."""
    seconds, nanos = divmod(mtime_ns, 1_000_000_000)
    if encoding == FILETIME:
        return str((seconds + _FILETIME_EPOCH_OFFSET) * 10_000_000 + nanos // 100)
    return str(seconds)


def _load_plugins() -> None:
    global _plugins_loaded
    if _plugins_loaded:
        return
    _plugins_loaded = True
    eps = importlib.metadata.entry_points()
    if hasattr(eps, "select"):
        found = list(eps.select(group=ENTRY_POINT_GROUP))
    else:  # Python 3.9 returns a dict of groups
        found = list(eps.get(ENTRY_POINT_GROUP, []))
    for ep in found:
        loaded = ep.load()
        if callable(loaded):
            loaded = loaded()
        for driver in [loaded] if isinstance(loaded, Driver) else loaded:
            register_driver(driver)


def lookup(type_: str, name: str) -> Optional[Driver]:
    driver = _drivers.get((type_, name))
    if driver is None:
        _load_plugins()
        driver = _drivers.get((type_, name))
    return driver


def find_by_name(name: str) -> List[Driver]:
    """Every driver with this name, whatever its type (used to read brief form)."""
    _load_plugins()
    return [d for (_t, n), d in sorted(_drivers.items()) if n == name]


class Rules:
    """What the renderer asks the registry (single-output test and defaults)."""

    def single_output(self, type_: str, driver: str) -> bool:
        # Every registered driver has one output type, so "type+" may be dropped.
        return lookup(type_, driver) is not None

    def default(self, type_: str, driver: str, key: str) -> Optional[str]:
        found = lookup(type_, driver)
        return found.default(key) if found else None


def time_encoding_for(ns_driver: str) -> str:
    found = lookup("ns", ns_driver)
    return found.time_encoding if found else UNIX_SECONDS


# --- native scheme codecs -------------------------------------------------


def _lower_authority(element):
    """smb and nfs: host names compare case-insensitively, so write them in lower case."""
    from dataclasses import replace

    return replace(element, authority=element.authority.lower())


CODECS: Dict[str, Callable] = {"smb": _lower_authority, "nfs": _lower_authority}


# --- the standard drivers -------------------------------------------------

_ROOT_DEVICES = ("nvme", "sata", "scsi", "usb", "virtio", "mmc", "dvdrom", "disk")
_FILE_SYSTEMS = (
    "ext2", "ext3", "ext4", "xfs", "btrfs", "f2fs", "vfat", "exfat", "iso9660", "udf",
    "squashfs", "hfsplus", "jfs", "reiserfs", "bcachefs", "erofs", "refs",
)  # fmt: skip


_FORMATS = ("safetensors", "gguf", "hdf5", "elf")


def _register_standard_drivers() -> None:
    for name in _ROOT_DEVICES:
        register_driver(Driver("dev", name))
    register_driver(Driver("dev", "loop", input_types=("dat",)))
    block_inputs = ("dev", "dat")
    register_driver(Driver("dev", "gpt", block_inputs, families=(("guid", "index"),)))
    register_driver(Driver("dev", "mbr", block_inputs, families=(("index",),)))
    register_driver(Driver("dev", "luks", block_inputs, families=(("uuid",),)))
    register_driver(Driver("dev", "lvm", block_inputs, families=(("uuid", "name"),)))
    register_driver(Driver("dev", "md", block_inputs, families=(("uuid",),)))
    for name in _FILE_SYSTEMS:
        register_driver(Driver("ns", name, block_inputs))
    register_driver(Driver("ns", "ntfs", block_inputs, time_encoding=FILETIME))
    # Stands for a step that resolve could not name; validate refuses a chain with it (README section 2).
    register_driver(Driver("dev", UNKNOWN, block_inputs))
    # An archive may have a name twice: the last one is the default, as with a plain GNU tar extract.
    for name in ("zip", "tar"):
        register_driver(Driver("ns", name, block_inputs, defaults=(("id.occurrence", "last"),)))
    register_driver(Driver("dat", "gzip", input_types=("dat",)))
    # pparse selectors (PPARSE-DRAFT.md): byte ranges, parse-tree nodes, named format parts.
    register_driver(Driver("dat", "slice", input_types=("dat",)))
    register_driver(Driver("ns", "pparse", input_types=("dat",)))
    for name in _FORMATS:
        register_driver(Driver("ns", name, input_types=("dat",)))
    register_driver(Driver("ns", "safetensors-index", input_types=("dat",), references=("id.shard",)))
    # Root remote namespaces (native schemes).
    for name in ("smb", "nfs", "s3", "https", "ftp", "file"):
        register_driver(Driver("ns", name, native=True))


_register_standard_drivers()


# --- file system name maps ------------------------------------------------

_LINUX_FS = {
    "ext2": "ext2", "ext3": "ext3", "ext4": "ext4", "xfs": "xfs", "btrfs": "btrfs", "f2fs": "f2fs",
    "vfat": "vfat", "msdos": "vfat", "exfat": "exfat", "ntfs": "ntfs", "ntfs3": "ntfs",
    "iso9660": "iso9660", "udf": "udf", "squashfs": "squashfs", "hfsplus": "hfsplus", "jfs": "jfs",
    "reiserfs": "reiserfs", "bcachefs": "bcachefs", "erofs": "erofs",
}  # fmt: skip

_WINDOWS_FS = {
    "NTFS": "ntfs", "FAT": "vfat", "FAT32": "vfat", "EXFAT": "exfat", "REFS": "refs",
    "CDFS": "iso9660", "UDF": "udf",
}  # fmt: skip


def sanitize(text: str) -> str:
    """Lower-case ASCII; keep letters, digits, '-' and '.'; everything else becomes '-'."""
    out = []
    for char in text:
        lower = char.lower() if char.isascii() else "-"
        out.append(lower if (lower.isalnum() or lower in "-.") else "-")
    return "".join(out) or "unknown"


def ns_for_linux_fs(fstype: str) -> Tuple[str, bool]:
    """Map a mountinfo file system type to an ns driver name; known is False if unregistered."""
    if fstype in _LINUX_FS:
        return _LINUX_FS[fstype], True
    return sanitize(fstype), False


def ns_for_windows_fs(fsname: str) -> Tuple[str, bool]:
    """Map a GetVolumeInformation file system name to an ns driver name."""
    mapped = _WINDOWS_FS.get(fsname.upper())
    if mapped:
        return mapped, True
    return sanitize(fsname), False
