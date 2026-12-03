"""Short constructors for generating unipaths from code.

Keyword arguments become filters: the first '_' separates the prefix from the
rest, so is_size=9120 gives is.size=9120 and hint_volume_id gives
hint.volume_id. Anything else raises ValueError. For other keys, build the
Element yourself with Filter(...).
"""

from __future__ import annotations

from typing import Any, Dict, Iterable, List, Mapping, Optional, Union

from thirdparty.unipath import hashing
from thirdparty.unipath.model import Anchor, Element, ElementType, Filter, Param, RESERVED_PREFIXES


def _filters(kwargs: Dict[str, Any]) -> List[Filter]:
    out = []
    for name, value in kwargs.items():
        prefix, sep, rest = name.partition("_")
        if not sep or not rest or prefix + "." not in RESERVED_PREFIXES:
            raise ValueError("filter argument %r must look like id_..., is_..., hint_... or cred_..." % name)
        key = prefix + "." + rest
        if key == "is.hash" and not isinstance(value, str):
            if isinstance(value, Mapping):
                value = hashing.format_hash(value)
            else:
                value = hashing.format_entries(value)
        out.append(Filter(key, str(value)))
    return out


def _name(path: str) -> str:
    """Split the delimiter from the name: "/etc/x" is name "etc/x", "//etc/x" is "/etc/x".

    A path with no leading '/' is taken as the name itself."""
    return path[1:] if path.startswith("/") else path


def dev(driver: str, **filters: Any) -> Element:
    """A device element. Its path is always '/'; select with id_* filters."""
    return Element(ElementType.DEV, driver, filters=tuple(_filters(filters)))


def ns(driver: str, path: str = "/", **filters: Any) -> Element:
    """A namespace element such as ns+ext4:/home/me/a.zip."""
    return Element(ElementType.NS, driver, name=_name(path), filters=tuple(_filters(filters)))


def dat(driver: Optional[str] = None, **filters: Any) -> Element:
    """A byte-stream element: bare dat: or a transform such as dat+gzip:/."""
    return Element(ElementType.DAT, driver or "", filters=tuple(_filters(filters)))


def native(
    scheme: str,
    authority: str = "",
    path: str = "/",
    keys: Iterable[Union[Param, tuple]] = (),
    type: str = "ns",  # noqa: A002 - mirrors the Element field
    **filters: Any,
) -> Element:
    """An element in a native scheme, such as s3://bucket/key?versionId=..."""
    params = tuple(k if isinstance(k, Param) else Param(*k) for k in keys)
    return Element(
        ElementType(type), scheme, native=True, authority=authority, name=_name(path),
        native_keys=params, filters=tuple(_filters(filters)),
    )  # fmt: skip


def anchor(uuid: str, host: str, path: str = "") -> Anchor:
    """unipath://<uuid>.<host>[/path]"""
    return Anchor(uuid, host, _name(path))


__all__ = ["dev", "ns", "dat", "native", "anchor"]
