"""Types shared by the platform probers, and the steps that turn file facts
into unipath elements (README sections 5 and 8; Go: internal/probe)."""

from __future__ import annotations

import os
import stat
from dataclasses import dataclass, field
from typing import List, Optional, Sequence

from thirdparty.unipath import hashing, registry
from thirdparty.unipath.model import Chain, Element, ElementType

DEFAULT_MAX_DEPTH = 8  # bounds loop-device backing-file recursion


class ResolveError(Exception):
    """A path could not be resolved at all (as opposed to a partial chain)."""


@dataclass
class ResolveOptions:
    no_follow: bool = False
    hash: Sequence[str] = ("sha256",)  # validated algorithm names
    no_hash: bool = False
    max_bytes: int = 0  # skip hashing files larger than this (0 = no limit)
    sysroot: str = ""
    max_depth: int = 0  # loop recursion limit; 0 means DEFAULT_MAX_DEPTH


@dataclass(frozen=True)
class Diag:
    level: str  # "info" or "warn"
    msg: str


@dataclass
class ResolveResult:
    input: str = ""
    real_path: str = ""
    kind: str = ""  # file, dir, other
    elements: List[Element] = field(default_factory=list)
    diags: List[Diag] = field(default_factory=list)
    # Partial: steps are missing at the start or, as dev+unknown, in the middle. Not a valid unipath.
    partial: bool = False

    @property
    def chain(self) -> Chain:
        return Chain(self.elements)

    def warn(self, msg: str) -> None:
        self.diags.append(Diag("warn", msg))

    def info(self, msg: str) -> None:
        self.diags.append(Diag("info", msg))


@dataclass
class Facts:
    """The file attributes the tool reports."""

    regular: bool = False
    dir: bool = False
    size: int = 0
    mtime_ns: Optional[int] = None  # nanoseconds since 1970
    inode: Optional[int] = None

    @classmethod
    def from_stat(cls, st: os.stat_result, with_inode: bool = True) -> "Facts":
        return cls(
            regular=stat.S_ISREG(st.st_mode),
            dir=stat.S_ISDIR(st.st_mode),
            size=st.st_size,
            mtime_ns=st.st_mtime_ns,
            inode=st.st_ino if with_inode else None,
        )

    @property
    def kind(self) -> str:
        if self.regular:
            return "file"
        if self.dir:
            return "dir"
        return "other"


def is_gap(element: Element) -> bool:
    return element.type is ElementType.DEV and element.driver == registry.UNKNOWN


def with_gap(elements: List[Element]) -> List[Element]:
    """The chain with dev+unknown at its end, for a step that is there and cannot be named
    (README section 2). An empty chain stays empty: it shows by itself that its start is missing."""
    if not elements or is_gap(elements[-1]):
        return elements
    return elements + [Element(ElementType.DEV, registry.UNKNOWN)]


def _same_file(facts: Facts, st: os.stat_result) -> bool:
    """Is the open file the one that facts describe?"""
    return (
        (facts.inode is None or facts.inode == st.st_ino)
        and facts.mtime_ns == st.st_mtime_ns
        and facts.size == st.st_size
    )


def hash_file(path: str, algorithms: Sequence[str], facts: Facts, res: ResolveResult):
    """Open path once, hash it, and return (sums, size) only if it is still the file
    that facts describe and did not change underneath us. Otherwise warn and return None."""
    try:
        handle = open(path, "rb", buffering=0)
    except OSError as err:
        res.warn("cannot open for hashing: %s" % err)
        return None
    with handle:
        try:
            before = os.fstat(handle.fileno())
        except OSError as err:
            res.warn("cannot stat open file: %s" % err)
            return None
        if not stat.S_ISREG(before.st_mode):
            res.warn("not a regular file at open time, not hashing")
            return None
        if not _same_file(facts, before):
            res.warn("file changed before hashing, hash omitted")
            return None
        try:
            result = hashing.compute(handle, algorithms)
        except OSError as err:
            res.warn("read error while hashing: %s" % err)
            return None
        try:
            after = os.fstat(handle.fileno())
        except OSError:
            after = None
    if (
        after is None
        or result.size != before.st_size
        or after.st_size != before.st_size
        or after.st_mtime_ns != before.st_mtime_ns
    ):
        res.warn(
            "file changed while hashing (read %d bytes, size was %d), hash omitted"
            % (result.size, before.st_size)
        )
        return None
    return hashing.format_hash(result.sums), before.st_size


def finish(res: ResolveResult, target: str, facts: Facts, opts: ResolveOptions) -> None:
    """Add the file facts to a chain whose last element is the ns element naming
    the target: is.inode and is.mtime on the ns element, and for a regular file a
    trailing dat element carrying is.hash and is.size."""
    if not res.elements:
        return
    ns = res.elements[-1]
    if facts.inode is not None:
        ns = ns.with_filter("is.inode", facts.inode, "stat")
    if facts.mtime_ns is not None:
        encoding = registry.time_encoding_for(ns.driver)
        ns = ns.with_filter("is.mtime", registry.encode_time(encoding, facts.mtime_ns), "stat")
    res.elements[-1] = ns
    if not facts.regular:
        if not facts.dir:
            res.info("target is not a regular file or directory; no content facts")
        return
    dat = Element(ElementType.DAT)
    skip = ""
    if opts.no_hash:
        skip = "hashing disabled"
    elif opts.max_bytes > 0 and facts.size > opts.max_bytes:
        skip = "file is %d bytes, above --max-bytes" % facts.size
    hashed = None
    if skip:
        res.info("%s: no hash" % skip)
    else:
        hashed = hash_file(target, opts.hash, facts, res)
    if hashed is not None:
        sums, size = hashed
        dat = dat.with_filter("is.hash", sums, "read").with_filter("is.size", size, "stat")
    else:
        dat = dat.with_filter("is.size", facts.size, "stat")
    res.elements.append(dat)
