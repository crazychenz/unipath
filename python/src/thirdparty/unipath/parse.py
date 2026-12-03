"""Parse unipath strings back into the model (README section 3).

This is the inverse of render.py. Accepted inputs: a '#'-joined string, a
sequence of element strings (shell arguments), or a JSON array of element
strings. Both canonical and brief forms are read.
"""

from __future__ import annotations

import json
import re
import warnings
from typing import List, Optional, Sequence, Tuple

from thirdparty.unipath import encode, hashing, registry
from thirdparty.unipath.model import (
    Anchor,
    Chain,
    Element,
    ElementType,
    Filter,
    Item,
    Param,
    is_reserved,
)

_SCHEME = re.compile(r"^[A-Za-z][A-Za-z0-9+.\-]*$")
_UUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
_DNS_LABEL = r"[A-Za-z0-9](?:[A-Za-z0-9\-]*[A-Za-z0-9])?"
_DNS_NAME = re.compile(r"^%s(?:\.%s)*$" % (_DNS_LABEL, _DNS_LABEL))
_TYPES = ("dev", "dat", "ns")


class ParseError(ValueError):
    """A string is not a well-formed unipath. index is the element number (or None)."""

    def __init__(self, message: str, text: str = "", index: Optional[int] = None) -> None:
        self.message = message
        self.text = text
        self.index = index
        where = "" if index is None else "element %d: " % index
        super().__init__("%s%s (in %r)" % (where, message, text))


def _decode(text: str, element: str) -> str:
    try:
        return encode.decode(text)
    except ValueError as err:
        raise ParseError(str(err), element) from None


def _parse_anchor(text: str) -> Anchor:
    rest = text[len("unipath://") :]
    if "?" in rest:
        raise ParseError("an anchor has no query", text)
    hostpart, slash, path = rest.partition("/")
    uuid, dot, host = hostpart.partition(".")
    if not dot or not _UUID.match(uuid):
        raise ParseError("an anchor needs a lower-case hyphenated UUID before the host", text)
    if not _DNS_NAME.match(host):
        raise ParseError("an anchor host must be a DNS name", text)
    return Anchor(uuid, host.lower(), _decode(path, text) if slash else "")


def _resolve_scheme(scheme: str, text: str, strict: bool) -> Tuple[ElementType, str, bool]:
    """Work out (type, driver, native) from the scheme text."""
    head, plus, tail = scheme.partition("+")
    if plus and head in _TYPES:
        if not tail:
            raise ParseError("missing driver after %r" % (head + "+"), text)
        found = registry.lookup(head, tail)
        if found is not None and found.native:
            raise ParseError("native scheme %r is written without %r" % (tail, head + "+"), text)
        return ElementType(head), tail, False
    if scheme == "dat":
        return ElementType.DAT, "", False
    if scheme in _TYPES:
        raise ParseError("%r needs a driver (%s+driver)" % (scheme, scheme), text)
    candidates = registry.find_by_name(scheme)
    if len(candidates) == 1:
        return ElementType(candidates[0].type), scheme, candidates[0].native
    if len(candidates) > 1:
        types = ", ".join(sorted(c.type for c in candidates))
        raise ParseError("driver %r exists as %s; write type+driver" % (scheme, types), text)
    if strict:
        raise ParseError("unknown scheme %r (write type+driver, or parse with strict=False)" % scheme, text)
    warnings.warn("unknown scheme %r kept as an opaque native element" % scheme, stacklevel=3)
    return ElementType.NS, scheme, True


def _parse_query(query: str, text: str) -> Tuple[List[Param], List[Filter]]:
    params: List[Param] = []
    filters: List[Filter] = []
    for part in query.split("&"):
        if part == "":
            raise ParseError("empty query item", text)
        raw_key, eq, raw_value = part.partition("=")
        key = _decode(raw_key, text)
        value = _decode(raw_value, text) if eq else None
        if key.startswith("~"):
            params.append(Param(key[1:], value))  # exactly one '~' removed; the key is native
        elif is_reserved(key):
            if value is None:
                raise ParseError("filter %r needs a value" % key, text)
            if key == "is.hash":
                value = hashing.expand_brief_hash(value)
            try:
                filters.append(Filter(key, value))
            except ValueError as err:
                raise ParseError(str(err), text) from None
        else:
            params.append(Param(key, value))
    return params, filters


def parse_element(text: str, strict: bool = True, normalize: bool = True) -> Item:
    """Parse one element string (canonical or brief)."""
    if text.startswith("unipath://"):
        return _parse_anchor(text)
    colon = text.find(":")
    if colon <= 0 or not _SCHEME.match(text[:colon]):
        raise ParseError("not an element: expected scheme:...", text)
    scheme = text[:colon].lower() if normalize else text[:colon]
    type_, driver, native = _resolve_scheme(scheme, text, strict)

    rest, question, query = text[colon + 1 :].partition("?")
    authority = ""
    # Only a native scheme has an authority. For every other element the first '/'
    # is the delimiter and the rest is the name, so "//etc/passwd" is name "/etc/passwd".
    if native and rest.startswith("//"):
        end = rest.find("/", 2)
        raw_authority, rest = (rest[2:], "") if end < 0 else (rest[2:end], rest[end:])
        authority = _decode(raw_authority, text)
    if rest and not rest.startswith("/"):
        raise ParseError("the path must start with '/'", text)
    name = _decode(rest[1:], text) if rest else ""

    params: List[Param] = []
    filters: List[Filter] = []
    if question:
        params, filters = _parse_query(query, text)
    element = Element(type_, driver, native, authority, name, tuple(params), tuple(filters))
    codec = registry.CODECS.get(driver) if (native and normalize) else None
    return codec(element) if codec else element


def parse_elements(strings: Sequence[str], strict: bool = True, normalize: bool = True) -> Chain:
    """Parse a sequence of element strings into a chain."""
    items = []
    for index, text in enumerate(strings):
        try:
            items.append(parse_element(text, strict, normalize))
        except ParseError as err:
            raise ParseError(err.message, err.text, index) from None
    return Chain(items)


def parse_chain(text: str, strict: bool = True, normalize: bool = True) -> Chain:
    """Parse a single string with elements joined by '#'."""
    if text == "":
        raise ParseError("empty chain", text)
    return parse_elements(text.split("#"), strict, normalize)


def parse_json(text: str, strict: bool = True, normalize: bool = True) -> Chain:
    """Parse a JSON array of element strings."""
    try:
        data = json.loads(text)
    except ValueError as err:
        raise ParseError("invalid JSON: %s" % err, text) from None
    if not isinstance(data, list) or not all(isinstance(s, str) for s in data):
        raise ParseError("expected a JSON array of strings", text)
    return parse_elements(data, strict, normalize)
