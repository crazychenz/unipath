"""Parse GUID partition tables (Go: internal/gpt)."""

from __future__ import annotations

import struct
import zlib
from dataclasses import dataclass, field
from typing import BinaryIO, List, Optional

MAX_ENTRIES_BYTES = 16 << 20


class NotGPT(Exception):
    """The primary header signature is absent."""


class BadGPT(Exception):
    """A GPT is present but damaged."""


def guid_string(raw: bytes) -> str:
    """Format a 16-byte on-disk GUID (the first three fields are little-endian)."""
    d1, d2, d3 = struct.unpack("<IHH", raw[0:8])
    return "%08x-%04x-%04x-%s-%s" % (d1, d2, d3, raw[8:10].hex(), raw[10:16].hex())


@dataclass
class Entry:
    index: int  # 1-based position in the entry array, which Linux uses as the partition number
    type_guid: str
    guid: str
    first_lba: int
    last_lba: int
    attribute: int
    name: str


@dataclass
class Table:
    sector_size: int
    disk_guid: str
    entries: List[Entry] = field(default_factory=list)
    used_backup: bool = False  # the primary header or entries were invalid

    def find(self, first_lba: int) -> Optional[Entry]:
        """The entry whose first LBA matches (in units of sector_size)."""
        for entry in self.entries:
            if entry.first_lba == first_lba:
                return entry
        return None

    def by_index(self, number: int) -> Optional[Entry]:
        for entry in self.entries:
            if entry.index == number:
                return entry
        return None


def _read_at(disk: BinaryIO, offset: int, size: int) -> bytes:
    disk.seek(offset)
    data = disk.read(size)
    if data is None or len(data) < size:
        raise OSError("short read at offset %d" % offset)
    return data


@dataclass
class _Header:
    my_lba: int
    alt_lba: int
    entries_lba: int
    disk_guid: str
    num_entries: int
    entry_size: int
    entries_crc: int


def _read_header(disk: BinaryIO, lba: int, sector: int) -> _Header:
    buf = _read_at(disk, lba * sector, sector)
    if buf[0:8] != b"EFI PART":
        raise NotGPT("no GPT signature")
    size = struct.unpack_from("<I", buf, 12)[0]
    if size < 92 or size > sector:
        raise BadGPT("bad header size %d" % size)
    want = struct.unpack_from("<I", buf, 16)[0]
    tmp = bytearray(buf[:size])
    tmp[16:20] = b"\0\0\0\0"
    if zlib.crc32(bytes(tmp)) != want:
        raise BadGPT("header CRC mismatch")
    my_lba, alt_lba = struct.unpack_from("<QQ", buf, 24)
    entries_lba, num_entries, entry_size, entries_crc = struct.unpack_from("<QIII", buf, 72)
    header = _Header(
        my_lba, alt_lba, entries_lba, guid_string(buf[56:72]), num_entries, entry_size, entries_crc
    )
    if entry_size < 128 or entry_size % 8 != 0:
        raise BadGPT("bad entry size %d" % entry_size)
    if num_entries * entry_size > MAX_ENTRIES_BYTES:
        raise BadGPT("entry array too large")
    return header


def _read_entries(disk: BinaryIO, header: _Header, sector: int) -> List[Entry]:
    total = header.num_entries * header.entry_size
    buf = _read_at(disk, header.entries_lba * sector, total)
    if zlib.crc32(buf) != header.entries_crc:
        raise BadGPT("entry array CRC mismatch")
    entries = []
    for i in range(header.num_entries):
        raw = buf[i * header.entry_size : (i + 1) * header.entry_size]
        if raw[0:16] == b"\0" * 16:
            continue
        first, last, attribute = struct.unpack_from("<QQQ", raw, 32)
        name = raw[56:128].decode("utf-16-le", "replace").split("\0", 1)[0]
        entries.append(
            Entry(i + 1, guid_string(raw[0:16]), guid_string(raw[16:32]), first, last, attribute, name)
        )
    return entries


def parse(disk: BinaryIO, sector_size: int, disk_bytes: int = 0) -> Table:
    """Read the GPT of a disk with the given logical sector size.

    disk_bytes is the disk size, used to find the backup header when the primary is
    damaged (0 if unknown). Raises NotGPT when the disk has no GPT, BadGPT when
    both copies are damaged."""
    if sector_size < 512 or sector_size & (sector_size - 1):
        raise BadGPT("bad sector size %d" % sector_size)
    header: Optional[_Header] = None
    try:
        header = _read_header(disk, 1, sector_size)
        return Table(sector_size, header.disk_guid, _read_entries(disk, header, sector_size))
    except NotGPT:
        raise
    except (BadGPT, OSError) as err:
        primary_error = err
    # The primary is damaged: try the backup header at the last LBA.
    if header is not None:
        last = header.alt_lba
    elif disk_bytes > 0:
        last = disk_bytes // sector_size - 1
    else:
        raise BadGPT(str(primary_error))
    try:
        backup = _read_header(disk, last, sector_size)
        entries = _read_entries(disk, backup, sector_size)
    except (BadGPT, NotGPT, OSError) as err:
        raise BadGPT("primary: %s; backup: %s" % (primary_error, err)) from None
    return Table(sector_size, backup.disk_guid, entries, used_backup=True)
