"""Digests carried by is.hash (README section 5).

The canonical form of an entry is algo:length:offset:value, where an empty
length means "to the end of the stream" and an empty offset means 0. Entries
are sorted by algorithm. The brief form is algo:value.
"""

from __future__ import annotations

import hashlib
import zlib
from dataclasses import dataclass
from typing import BinaryIO, Dict, Iterable, List, Mapping, Optional, Sequence

BUFFER_SIZE = 1 << 20


class _Crc32:
    """crc32 with the same interface as a hashlib object."""

    def __init__(self) -> None:
        self._value = 0

    def update(self, data: bytes) -> None:
        self._value = zlib.crc32(data, self._value)

    def hexdigest(self) -> str:
        return "%08x" % (self._value & 0xFFFFFFFF)


_HASHLIB_NAMES = ("md5", "sha1", "sha256", "sha512")
ALGORITHMS = tuple(sorted(_HASHLIB_NAMES + ("crc32",)))


def names() -> List[str]:
    """The supported algorithms, sorted."""
    return list(ALGORITHMS)


def _new(algorithm: str):
    if algorithm == "crc32":
        return _Crc32()
    try:
        # usedforsecurity=False keeps md5 usable on FIPS builds of OpenSSL.
        return hashlib.new(algorithm, usedforsecurity=False)
    except ValueError:
        raise ValueError("hash algorithm %r is not available in this Python build" % algorithm) from None


def validate(algorithms: Iterable[str]) -> List[str]:
    """Check and normalize a list: lower case, deduplicated, sorted."""
    seen = set()
    for name in algorithms:
        name = name.strip().lower()
        if not name:
            continue
        if name not in ALGORITHMS:
            raise ValueError("unknown hash algorithm %r (supported: %s)" % (name, ", ".join(ALGORITHMS)))
        _new(name)  # fails early if this build lacks the algorithm
        seen.add(name)
    return sorted(seen)


@dataclass
class HashResult:
    sums: Dict[str, str]  # algorithm -> lower-case hex
    size: int  # bytes read


def compute(stream: BinaryIO, algorithms: Sequence[str]) -> HashResult:
    """Hash a binary stream in one pass with all requested algorithms."""
    chosen = validate(algorithms)
    hashers = [(name, _new(name)) for name in chosen]
    buffer = bytearray(BUFFER_SIZE)
    view = memoryview(buffer)
    total = 0
    while True:
        count = stream.readinto(buffer)
        if not count:
            break
        chunk = view[:count]
        for _name, hasher in hashers:
            hasher.update(chunk)
        total += count
    return HashResult({name: hasher.hexdigest() for name, hasher in hashers}, total)


@dataclass(frozen=True)
class HashEntry:
    algorithm: str
    value: str
    length: Optional[int] = None  # None: to the end of the stream
    offset: Optional[int] = None  # None: byte 0

    def text(self) -> str:
        length = "" if self.length is None else str(self.length)
        offset = "" if self.offset is None else str(self.offset)
        return "%s:%s:%s:%s" % (self.algorithm, length, offset, self.value)


def format_entries(entries: Iterable[HashEntry]) -> str:
    """Canonical is.hash value: sorted, each (algorithm, length, offset) once."""
    ordered = sorted(
        entries, key=lambda e: (e.algorithm, -1 if e.length is None else e.length, e.offset or 0)
    )
    keys = [(e.algorithm, e.length, e.offset) for e in ordered]
    if len(set(keys)) != len(keys):
        raise ValueError("is.hash has a repeated (algorithm, length, offset)")
    return ",".join(e.text() for e in ordered)


def format_hash(sums: Mapping[str, str]) -> str:
    """Canonical is.hash for whole-stream digests: {algorithm: hex}."""
    return format_entries(HashEntry(name, value) for name, value in sums.items())


def brief_hash(value: str) -> str:
    """Shorten entries with default length and offset to algo:value."""
    parts = value.split(",")
    for i, part in enumerate(parts):
        fields = part.split(":")
        if len(fields) == 4 and fields[1] == "" and fields[2] == "" and fields[3] != "":
            parts[i] = fields[0] + ":" + fields[3]
    return ",".join(parts)


def expand_brief_hash(value: str) -> str:
    """Inverse of brief_hash: algo:value becomes algo:::value."""
    parts = value.split(",")
    for i, part in enumerate(parts):
        fields = part.split(":")
        if len(fields) == 2:
            parts[i] = "%s:::%s" % (fields[0], fields[1])
    return ",".join(parts)
