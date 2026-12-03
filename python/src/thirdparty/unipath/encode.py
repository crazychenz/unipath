"""Percent-encoding rules of the unipath grammar (README section 3).

Unreserved characters are never encoded, hex digits are upper case, and each
context (path, query, authority) has its own set of characters that may stay
literal. A raw '#' is always encoded because '#' is the chain separator, and
"'" is always encoded so a whole chain can sit inside shell single quotes.

Strings may carry raw bytes that are not valid UTF-8 as surrogate escapes (the
os.fsdecode convention). They are turned back into the original bytes here.
"""

from __future__ import annotations

from typing import FrozenSet

UPPER_HEX = "0123456789ABCDEF"

_UNRESERVED = frozenset(b"abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-._~")


def _allowed(extra: str) -> FrozenSet[int]:
    return _UNRESERVED | frozenset(extra.encode("ascii"))


# Name part of an element path. ':' stays literal because NTFS stream syntax
# (name:stream) lives in the path.
PATH = _allowed("/:@!$&()*+,;=")
# Query keys and values.
QUERY = _allowed("/:@,!$()*;")
# host[:port] or bucket of a remote element.
AUTHORITY = _allowed(":!$&()*+,;=[]")


def to_bytes(text: str) -> bytes:
    """The bytes a string stands for (surrogate escapes become raw bytes)."""
    return text.encode("utf-8", "surrogateescape")


def from_bytes(data: bytes) -> str:
    """Inverse of to_bytes."""
    return data.decode("utf-8", "surrogateescape")


def encode(text: str, allowed: FrozenSet[int]) -> str:
    """Percent-encode every byte of text that is not in allowed."""
    out = []
    for byte in to_bytes(text):
        if byte in allowed:
            out.append(chr(byte))
        else:
            out.append("%" + UPPER_HEX[byte >> 4] + UPPER_HEX[byte & 15])
    return "".join(out)


def decode(text: str) -> str:
    """Reverse percent-encoding. A malformed escape raises ValueError."""
    if "%" not in text:
        return text
    raw = to_bytes(text)
    out = bytearray()
    i = 0
    while i < len(raw):
        if raw[i] != 0x25:  # '%'
            out.append(raw[i])
            i += 1
            continue
        digits = raw[i + 1 : i + 3]
        if len(digits) < 2:
            raise ValueError("truncated escape at %d" % i)
        if not all(chr(d) in "0123456789abcdefABCDEF" for d in digits):
            raise ValueError("bad escape at %d" % i)
        out.append(int(digits, 16))
        i += 3
    return from_bytes(bytes(out))
