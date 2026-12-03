"""Parse the four primary entries of a DOS partition table (Go: internal/mbr)."""

from __future__ import annotations

import struct
from dataclasses import dataclass, field
from typing import List, Optional


class NotMBR(Exception):
    """The 0x55AA boot signature is absent."""


@dataclass
class Entry:
    index: int  # 1..4
    type: int
    start_lba: int
    sectors: int


@dataclass
class Table:
    signature: int
    entries: List[Entry] = field(default_factory=list)  # used entries only
    protective: bool = False  # contains a 0xEE entry, so a GPT is expected

    def find(self, start_lba: int) -> Optional[Entry]:
        for entry in self.entries:
            if entry.start_lba == start_lba:
                return entry
        return None


def parse(sector: bytes) -> Table:
    """Read sector 0 (at least 512 bytes)."""
    if len(sector) < 512:
        raise ValueError("short sector: %d bytes" % len(sector))
    if sector[510] != 0x55 or sector[511] != 0xAA:
        raise NotMBR("no MBR boot signature")
    table = Table(struct.unpack_from("<I", sector, 440)[0])
    for i in range(4):
        raw = sector[446 + 16 * i : 446 + 16 * (i + 1)]
        if raw[4] == 0:
            continue
        if raw[4] == 0xEE:
            table.protective = True
        start, count = struct.unpack_from("<II", raw, 8)
        table.entries.append(Entry(i + 1, raw[4], start, count))
    return table
