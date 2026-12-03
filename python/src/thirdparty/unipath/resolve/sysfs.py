"""Everything the Linux prober reads from the running system, behind one object so
tests can point it at a generated tree (Go: probe/linux/sysfs.go, env_linux.go)."""

from __future__ import annotations

import os
import posixpath
import re
from dataclasses import dataclass
from typing import BinaryIO, Callable, Dict, List, Optional, Tuple


@dataclass
class Env:
    root: str  # prefix for every /proc, /sys, /run and /dev read ("/" for the real system)
    open_disk: Callable[[str], BinaryIO]  # opens the device node /dev/<name> for reading
    dev_number: Callable[[str], Tuple[int, int]]  # (major, minor) of a device node path

    def path(self, p: str) -> str:
        return os.path.join(self.root, p.lstrip("/"))

    def read_file(self, p: str) -> Optional[str]:
        try:
            with open(self.path(p), "rb") as handle:
                return handle.read().decode("utf-8", "replace").strip()
        except OSError:
            return None

    def exists(self, p: str) -> bool:
        return os.path.exists(self.path(p))

    def readdir(self, p: str) -> List[str]:
        try:
            return sorted(os.listdir(self.path(p)))
        except OSError:
            return []

    def open_text(self, p: str):
        return open(self.path(p), encoding="utf-8", errors="surrogateescape")

    def sys_dev(self, major: int, minor: int) -> Optional[str]:
        """Resolve /sys/dev/block/MAJ:MIN to the node's sysfs directory."""
        link = "/sys/dev/block/%d:%d" % (major, minor)
        try:
            target = os.readlink(self.path(link))
        except OSError:
            return None
        return posixpath.normpath(posixpath.join(posixpath.dirname(link), target))

    def udev_data(self, major: int, minor: int) -> Dict[str, str]:
        """Parse /run/udev/data/b<maj>:<min> (the E: property lines)."""
        props: Dict[str, str] = {}
        text = self.read_file_raw("/run/udev/data/b%d:%d" % (major, minor))
        for line in text.split("\n"):
            if line.startswith("E:") and "=" in line:
                key, _eq, value = line[2:].partition("=")
                props[key] = value
        return props

    def read_file_raw(self, p: str) -> str:
        try:
            with open(self.path(p), "rb") as handle:
                return handle.read().decode("utf-8", "replace")
        except OSError:
            return ""

    def read_dev_num(self, p: str) -> Optional[Tuple[int, int]]:
        text = self.read_file(p)
        if text is None:
            return None
        major, colon, minor = text.partition(":")
        if not colon:
            return None
        try:
            return int(major), int(minor)
        except ValueError:
            return None


def system_env(sysroot: str = "") -> Env:
    """An Env over the running system. sysroot (if set) prefixes every read, for tests."""

    def under_root(p: str) -> str:
        return os.path.join(sysroot, p.lstrip("/")) if sysroot else p

    def open_disk(name: str) -> BinaryIO:
        return open(under_root("/dev/" + name), "rb")

    def dev_number(p: str) -> Tuple[int, int]:
        rdev = os.stat(under_root(p)).st_rdev
        return os.major(rdev), os.minor(rdev)

    return Env(sysroot or "/", open_disk, dev_number)


_RE_ATA = re.compile(r"/ata\d+/")
_RE_USB = re.compile(r"/usb\d+/")


def classify(name: str, sys_path: str) -> str:
    """Name the root-device driver for a whole-disk sysfs node."""
    if name.startswith("nvme"):
        return "nvme"
    if name.startswith("sr"):
        return "dvdrom"
    if name.startswith("mmcblk"):
        return "mmc"
    if name.startswith("vd"):
        return "virtio"
    if _RE_USB.search(sys_path + "/"):
        return "usb"
    if "/virtio" in sys_path:
        return "virtio"
    if _RE_ATA.search(sys_path + "/"):
        return "sata"
    if name.startswith("sd"):
        return "scsi"
    return "disk"


def format_uuid(hex32: str) -> Optional[str]:
    """Insert hyphens into a 32 digit hex string (8-4-4-4-12), lower case."""
    if len(hex32) != 32:
        return None
    h = hex32.lower()
    return "-".join((h[0:8], h[8:12], h[12:16], h[16:20], h[20:]))


def format_lvm_uuid(text: str) -> Optional[str]:
    """Format a 32 character LVM UUID as 6-4-4-4-4-4-6."""
    if len(text) != 32:
        return None
    return "-".join((text[0:6], text[6:10], text[10:14], text[14:18], text[18:22], text[22:26], text[26:]))


def split_lvm_name(dm_name: str) -> Optional[str]:
    """Split a device-mapper name "vg-lv" into "vg/lv". Hyphens inside either name are doubled."""
    marker = "\x00"
    text = dm_name.replace("--", marker)
    vg, dash, lv = text.partition("-")
    if not dash or "-" in lv:
        return None
    return vg.replace(marker, "-") + "/" + lv.replace(marker, "-")
