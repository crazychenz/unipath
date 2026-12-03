"""Deterministic generators for test inputs. Nothing here is shipped and no sample
images are committed: GPT and MBR images and fake /proc, /sys and /run trees are
written fresh for each test."""

from __future__ import annotations

import io
import os
import struct
import tempfile
import unittest
import zlib
from typing import Dict, List, Optional, Sequence, Tuple

from thirdparty.unipath.resolve.sysfs import Env


def guid(d1: int, d2: int, d3: int, d4: bytes = b"") -> bytes:
    """An on-disk GUID from the numeric fields of its text form."""
    return struct.pack("<IHH", d1, d2, d3) + d4.ljust(8, b"\0")


def gpt_disk(
    sector: int,
    total_sectors: int,
    disk_guid: bytes,
    num_entries: int,
    parts: Sequence[Tuple[bytes, bytes, int, int, str]],  # (type guid, guid, first LBA, last LBA, name)
    corrupt_primary_header: bool = False,
    corrupt_primary_entries: bool = False,
) -> bytes:
    """A disk image: protective MBR, primary GPT and backup GPT, 128-byte entries."""
    image = bytearray(total_sectors * sector)
    image[446 + 4] = 0xEE
    struct.pack_into("<II", image, 446 + 8, 1, total_sectors - 1)
    image[510], image[511] = 0x55, 0xAA

    entries = bytearray(num_entries * 128)
    for i, (type_guid, part_guid, first, last, name) in enumerate(parts):
        entry = bytearray(128)
        entry[0:16], entry[16:32] = type_guid, part_guid
        struct.pack_into("<QQ", entry, 32, first, last)
        entry[56 : 56 + 2 * len(name)] = name.encode("utf-16-le")
        entries[i * 128 : (i + 1) * 128] = entry
    entry_sectors = (len(entries) + sector - 1) // sector

    def write(header_lba: int, alt_lba: int, entries_lba: int, bad_header: bool, bad_entries: bool) -> None:
        header = bytearray(92)
        header[0:8] = b"EFI PART"
        struct.pack_into("<II", header, 8, 0x00010000, 92)
        struct.pack_into("<QQ", header, 24, header_lba, alt_lba)
        struct.pack_into("<QQ", header, 40, 2 + entry_sectors, total_sectors - 2 - entry_sectors)
        header[56:72] = disk_guid
        struct.pack_into("<QIII", header, 72, entries_lba, num_entries, 128, zlib.crc32(bytes(entries)))
        struct.pack_into("<I", header, 16, zlib.crc32(bytes(header)))
        written = bytearray(entries)
        if bad_entries:
            written[0] ^= 0xFF
        if bad_header:
            header[20] ^= 0xFF
        image[header_lba * sector : header_lba * sector + 92] = header
        image[entries_lba * sector : entries_lba * sector + len(written)] = written

    write(1, total_sectors - 1, 2, corrupt_primary_header, corrupt_primary_entries)
    write(total_sectors - 1, 1, total_sectors - 1 - entry_sectors, False, False)
    return bytes(image)


def mbr_sector(signature: int, entries: Sequence[Tuple[int, int, int]]) -> bytes:
    """A 512-byte MBR with entries as (type, start LBA, sectors) for slots 1 to 4."""
    sector = bytearray(512)
    struct.pack_into("<I", sector, 440, signature)
    for i, (type_, start, count) in enumerate(entries):
        offset = 446 + 16 * i
        sector[offset + 4] = type_
        struct.pack_into("<II", sector, offset + 8, start, count)
    sector[510], sector[511] = 0x55, 0xAA
    return bytes(sector)


class FakeSystem:
    """A fake /proc, /sys and /run tree in a temporary directory."""

    def __init__(self, root: str) -> None:
        self.root = root
        self.mounts: List[str] = []
        self.disks: Dict[str, bytes] = {}  # /dev/<name> images
        self.devnum: Dict[str, Tuple[int, int]] = {}

    def file(self, path: str, content: str) -> None:
        full = os.path.join(self.root, path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w") as handle:
            handle.write(content)

    def node(self, major: int, minor: int, sysdir: str, attrs: Optional[Dict[str, str]] = None) -> None:
        """Register a block device: its sysfs dir, its dev file and the /sys/dev/block link."""
        link = os.path.join(self.root, "sys/dev/block/%d:%d" % (major, minor))
        os.makedirs(os.path.dirname(link), exist_ok=True)
        os.symlink("../../" + sysdir[len("sys/") :], link)
        self.file(sysdir + "/dev", "%d:%d\n" % (major, minor))
        for key, value in (attrs or {}).items():
            self.file(sysdir + "/" + key, value + "\n")

    def udev(self, major: int, minor: int, props: Dict[str, str]) -> None:
        lines = ["S:disk/by-id/x"] + ["E:%s=%s" % item for item in props.items()]
        self.file("run/udev/data/b%d:%d" % (major, minor), "\n".join(lines) + "\n")

    def mount(
        self, major: int, minor: int, root: str, point: str, fstype: str, source: str, superopts: str = "rw"
    ) -> None:
        self.mounts.append(
            "%d 1 %d:%d %s %s rw - %s %s %s"
            % (
                len(self.mounts) + 30,
                major,
                minor,
                root,
                point.replace(" ", "\\040"),
                fstype,
                source,
                superopts,
            )
        )

    def env(self) -> Env:
        self.file("proc/self/mountinfo", "\n".join(self.mounts) + "\n")

        def open_disk(name: str):
            if name in self.disks:
                return io.BytesIO(self.disks[name])
            raise PermissionError(13, "Permission denied")

        def dev_number(path: str) -> Tuple[int, int]:
            if path in self.devnum:
                return self.devnum[path]
            raise FileNotFoundError(path)

        return Env(self.root, open_disk, dev_number)


class TempDirCase(unittest.TestCase):
    """A TestCase with a real temporary directory (symlinks resolved) per test."""

    def make_dir(self) -> str:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        return os.path.realpath(tmp.name)

    def write_file(self, directory: str, name: str, content: str) -> str:
        path = os.path.join(directory, name)
        with open(path, "w") as handle:
            handle.write(content)
        return path
