"""Canonical and brief rendering (README sections 3 and 4)."""

from __future__ import annotations

from typing import Any, Dict, Optional

from thirdparty.unipath import encode, hashing, registry
from thirdparty.unipath.model import Anchor, Element, Form, Item, is_reserved


def scheme(element: Element, form: Form, rules: Optional[registry.Rules] = None) -> str:
    """The scheme part: a native scheme name, "dat", "driver" or "type+driver"."""
    if element.native:
        return element.driver
    if element.driver == "":
        return element.type.value
    rules = rules or registry.Rules()
    if form is Form.BRIEF and rules.single_output(element.type.value, element.driver):
        return element.driver
    return element.type.value + "+" + element.driver


def _escape_native_key(key: str) -> str:
    """A native key that looks reserved, or starts with '~', gets one extra '~'."""
    if is_reserved(key) or key.startswith("~"):
        return "~" + key
    return key


def _sort_key(f):
    return (encode.to_bytes(f.key), encode.to_bytes(f.value))


def render_element(
    element: Element, form: Form = Form.CANONICAL, rules: Optional[registry.Rules] = None
) -> str:
    rules = rules or registry.Rules()
    out = [scheme(element, form, rules), ":"]
    if element.authority:
        out.append("//" + encode.encode(element.authority, encode.AUTHORITY))
    if element.name or element.authority or form is Form.CANONICAL:
        out.append("/")
    out.append(encode.encode(element.name, encode.PATH))

    query = []
    for param in element.native_keys:
        text = encode.encode(_escape_native_key(param.key), encode.QUERY)
        if param.value is not None:
            text += "=" + encode.encode(param.value, encode.QUERY)
        query.append(text)
    for f in sorted(element.filters, key=_sort_key):
        value = f.value
        if form is Form.BRIEF:
            default = rules.default(element.type.value, element.driver, f.key)
            if default is not None and default == value:
                continue
            if f.key == "is.hash":
                value = hashing.brief_hash(value)
        query.append(encode.encode(f.key, encode.QUERY) + "=" + encode.encode(value, encode.QUERY))
    if query:
        out.append("?" + "&".join(query))
    return "".join(out)


def render_anchor(anchor: Anchor) -> str:
    text = "unipath://%s.%s" % (anchor.uuid, anchor.host)
    if anchor.name:
        text += "/" + encode.encode(anchor.name, encode.PATH)
    return text


def item_dict(item: Item) -> Dict[str, Any]:
    """One element as printed by `resolve --json`."""
    if isinstance(item, Anchor):
        text = render_anchor(item)
        return {"scheme": "unipath", "canonical": text, "brief": text}
    out: Dict[str, Any] = {
        "scheme": scheme(item, Form.CANONICAL),
        "canonical": render_element(item, Form.CANONICAL),
        "brief": render_element(item, Form.BRIEF),
    }
    if item.filters:
        out["filters"] = [
            {
                k: v
                for k, v in (("key", f.key), ("value", f.value), ("source", f.source))
                if k != "source" or v
            }
            for f in item.filters
        ]
    return out


__all__ = ["scheme", "render_element", "render_anchor", "item_dict"]
