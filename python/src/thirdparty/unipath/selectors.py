"""Selector rules of the pparse additions (PPARSE-DRAFT.md): ``dat+slice``, ``ns+pparse`` and
references in ``id.*`` values.

``check_selector`` returns a problem string or None, ``references`` lists the id.* values
that name another entity. Entity identity (UUIDs) is not here.
"""

from __future__ import annotations

import re
from typing import List, NamedTuple, Optional

from thirdparty.unipath import registry
from thirdparty.unipath.model import Chain, Element

_DECIMAL = re.compile(r"(0|[1-9][0-9]*)\Z")
_DIGEST = re.compile(r"[0-9a-f]{64}\Z")
_SCHEME = re.compile(r"[A-Za-z][A-Za-z0-9+.\-]*:")
U64_MAX = (1 << 64) - 1


def _decimal(text: Optional[str]) -> bool:
    return text is not None and _DECIMAL.match(text) is not None and int(text) <= U64_MAX


def _once(values: List[str], key: str) -> Optional[str]:
    if len(values) != 1:
        return "%s must appear exactly once" % key
    return None


def check_selector(element: Element) -> Optional[str]:
    """The first rule the element breaks, or None. Only slice and pparse have rules."""
    if element.native or element.driver not in ("slice", "pparse"):
        return None
    if element.driver == "slice" and element.type.value == "dat":
        if element.name != "":
            return "dat+slice has the path '/'"
        keys = [p.key for p in element.native_keys]
        if sorted(keys) != ["length", "offset"]:
            return "dat+slice takes exactly the keys offset and length"
        for p in element.native_keys:
            if not _decimal(p.value):
                return "%s must be a non-negative decimal integer" % p.key
        return None
    if element.driver == "pparse" and element.type.value == "ns":
        if element.native_keys:
            return "ns+pparse has no native keys"
        if element.name != "" and not all(_decimal(part) for part in element.name.split("/")):
            return "the ns+pparse path is a list of decimal child indexes"
        for key in ("id.parser", "id.pversion"):
            values = [f.value for f in element.filters if f.key == key]
            problem = _once(values, key)
            if problem or values[0] == "":
                return problem or "%s must not be empty" % key
        fixed = [f.value for f in element.filters if f.key == "id.fixed"]
        if len(fixed) > 1 or (fixed and not _DIGEST.match(fixed[0])):
            return "id.fixed is one lower-case SHA-256 hex digest"
    return None


class Reference(NamedTuple):
    key: str
    kind: str  # "absolute": a complete unipath; "relative": a path with no scheme
    value: str  # the decoded value as written
    chain: Optional[Chain]  # the parsed chain of an absolute reference


def references(element: Element, strict: bool = False) -> List[Reference]:
    """The id.* values the registry declares as references for this element's driver."""
    from thirdparty.unipath.parse import parse_chain

    driver = registry.lookup(element.type.value, element.driver)
    if driver is None or not driver.references:
        return []
    out = []
    for f in element.filters:
        if f.key in driver.references:
            if _SCHEME.match(f.value) or f.value.startswith("unipath://"):
                out.append(Reference(f.key, "absolute", f.value, parse_chain(f.value, strict=strict)))
            else:
                out.append(Reference(f.key, "relative", f.value, None))
    return out
