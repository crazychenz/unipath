"""Parse /proc/self/mountinfo and find the mount holding a path (Go: probe/linux/mountinfo.go)."""

from __future__ import annotations

import posixpath
import re
from dataclasses import dataclass
from typing import Iterable, List, Optional

from thirdparty.unipath import encode


@dataclass
class Mount:
    id: int
    parent: int
    major: int
    minor: int
    root: str
    point: str
    opts: str
    fstype: str
    source: str
    super_opts: str = ""


_OCTAL_ESCAPE = re.compile(rb"\\([0-7]{3})")


def unescape(text: str) -> str:
    """Decode the \\ooo octal escapes mountinfo uses for space, tab, newline and backslash."""
    if "\\" not in text:
        return text
    raw = encode.to_bytes(text)
    return encode.from_bytes(_OCTAL_ESCAPE.sub(lambda m: bytes([min(int(m.group(1), 8), 255)]), raw))


def parse(lines: Iterable[str]) -> List[Mount]:
    """Parse the lines of a mountinfo file. Malformed lines are skipped."""
    mounts = []
    for line in lines:
        fields = line.split()
        if "-" not in fields:
            continue
        sep = fields.index("-")
        if sep < 6 or len(fields) < sep + 3:
            continue
        try:
            number = int(fields[0])
            parent = int(fields[1])
            major_text, minor_text = fields[2].split(":")
            major, minor = int(major_text), int(minor_text)
        except ValueError:
            continue
        mounts.append(
            Mount(
                id=number, parent=parent, major=major, minor=minor,
                root=unescape(fields[3]), point=unescape(fields[4]), opts=fields[5],
                fstype=fields[sep + 1], source=unescape(fields[sep + 2]),
                super_opts=fields[sep + 3] if len(fields) > sep + 3 else "",
            )
        )  # fmt: skip
    return mounts


def clean(path: str) -> str:
    """Like Go's path.Clean for absolute paths ("//a" becomes "/a")."""
    result = posixpath.normpath(path)
    if result.startswith("//"):
        result = "/" + result.lstrip("/")
    return result


def find_mount(mounts: List[Mount], real_path: str) -> Optional[Mount]:
    """The mount holding real_path: the longest mount point that is a path-component
    prefix, and among equal ones the one listed last (the topmost when stacked)."""
    real_path = clean(real_path)
    best: Optional[Mount] = None
    best_len = -1
    for mount in mounts:
        point = clean(mount.point)
        if point != "/" and real_path != point and not real_path.startswith(point + "/"):
            continue
        if best is None or len(point) >= best_len:
            best, best_len = mount, len(point)
    return best


def ns_path(mount: Mount, real_path: str) -> str:
    """The path inside the file system: the mount's root within it (non-empty for bind
    mounts and btrfs subvolumes) plus the part of real_path below the mount point.
    The result has no leading slash."""
    point = clean(mount.point)
    rel = clean(real_path)
    if rel.startswith(point):
        rel = rel[len(point) :]
    rel = rel.strip("/")
    root = mount.root.strip("/")
    if root and rel:
        return root + "/" + rel
    return root or rel
