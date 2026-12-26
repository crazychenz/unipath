"""Immutable values for unipath elements and chains (README sections 1, 3 and 4).

An Element is one encapsulation: a driver, a locator and annotations. A Chain is
an ordered tuple of elements, root first. Everything here is frozen and
hashable, so chains can be shared freely.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field, replace
from enum import Enum
from typing import Any, Dict, Iterable, Iterator, List, Optional, Tuple, Union

# The closed set of annotation prefixes (README section 3).
RESERVED_PREFIXES = ("id.", "is.", "hint.", "cred.")


def is_reserved(key: str) -> bool:
    return key.startswith(RESERVED_PREFIXES)


class ElementType(str, Enum):
    DEV = "dev"  # a physical or virtual device
    DAT = "dat"  # a byte stream
    NS = "ns"  # a namespace mapping keys to data


class Form(Enum):
    CANONICAL = "canonical"
    BRIEF = "brief"


@dataclass(frozen=True)
class Param:
    """A native query key. A value of None is a bare key, written without '='."""

    key: str
    value: Optional[str] = None


@dataclass(frozen=True)
class Filter:
    """An annotation: a query key with one of the reserved prefixes."""

    key: str
    value: str
    # Which source supplied the fact (for JSON provenance). Never rendered,
    # and ignored when comparing filters.
    source: str = field(default="", compare=False)

    def __post_init__(self) -> None:
        if not is_reserved(self.key) or self.key in RESERVED_PREFIXES:
            raise ValueError(
                "filter key %r must start with one of %s and name something after it"
                % (self.key, ", ".join(RESERVED_PREFIXES))
            )


@dataclass(frozen=True)
class Element:
    type: ElementType
    driver: str = ""  # empty for the bare dat: pass-through
    native: bool = False  # a native scheme: written under its own name, no "type+"
    authority: str = ""
    # The name after the first '/', decoded. "etc/passwd" and "/etc/passwd"
    # are different names (README section 3).
    name: str = ""
    native_keys: Tuple[Param, ...] = ()  # locator keys, original order, never sorted
    filters: Tuple[Filter, ...] = ()  # id. is. hint. cred. keys

    def __post_init__(self) -> None:
        object.__setattr__(self, "type", ElementType(self.type))
        object.__setattr__(self, "native_keys", tuple(self.native_keys))
        object.__setattr__(self, "filters", tuple(self.filters))

    def filter(self, key: str) -> Optional[str]:
        """The value of the first filter with this key, if any."""
        for f in self.filters:
            if f.key == key:
                return f.value
        return None

    def with_filter(self, key: str, value: Any, source: str = "") -> "Element":
        """A copy with one more filter."""
        return replace(self, filters=self.filters + (Filter(key, str(value), source),))

    def scheme(self, form: Form = Form.CANONICAL) -> str:
        from thirdparty.unipath import render

        return render.scheme(self, form)

    def render(self, form: Form = Form.CANONICAL) -> str:
        from thirdparty.unipath import render

        return render.render_element(self, form)

    def __str__(self) -> str:
        return self.render()

    def identity_fields(self) -> tuple:
        """What README section 4 puts in the identity string: the driver, the normalized
        locator, and the selecting id. filters. For an alternate-key family only the
        primary key is kept. Raises ValueError if there is no identity yet: for dev+unknown,
        and if a family is there without its primary key. (UUID derivation itself is not
        implemented.)"""
        from thirdparty.unipath import registry

        driver = registry.lookup(self.type.value, self.driver)
        if self.type is ElementType.DEV and self.driver == registry.UNKNOWN:
            raise ValueError("dev+unknown has no identity: the step is not known")
        have = {f.key for f in self.filters}
        selecting = []
        for f in self.filters:
            if not f.key.startswith("id."):
                continue
            short = f.key[len("id.") :]
            primary = driver.primary_key(short) if driver else None
            if primary is not None and primary != short:
                if "id." + primary not in have:
                    raise ValueError(
                        "%s+%s has no identity yet: id.%s is not known, only %s"
                        % (self.type.value, self.driver, primary, f.key)
                    )
                continue
            selecting.append((f.key, f.value))
        locator = tuple((p.key, p.value) for p in self.native_keys)
        return (self.type.value, self.driver, self.authority, self.name, locator, tuple(sorted(selecting)))


@dataclass(frozen=True)
class Anchor:
    """unipath://<uuid>.<index-host>[/path]: a reference to an entity in the index (README section 3)."""

    uuid: str
    host: str
    name: str = ""

    def render(self, form: Form = Form.CANONICAL) -> str:
        from thirdparty.unipath import render

        return render.render_anchor(self)

    def __str__(self) -> str:
        return self.render()


Item = Union[Element, Anchor]


class Chain:
    """An ordered, immutable sequence of elements, root first."""

    __slots__ = ("_items",)

    def __init__(self, items: Iterable[Item] = ()) -> None:
        self._items: Tuple[Item, ...] = tuple(items)

    @classmethod
    def of(cls, *items: Item) -> "Chain":
        return cls(items)

    def __iter__(self) -> Iterator[Item]:
        return iter(self._items)

    def __len__(self) -> int:
        return len(self._items)

    def __getitem__(self, index):
        if isinstance(index, slice):
            return Chain(self._items[index])
        return self._items[index]

    def __eq__(self, other: object) -> bool:
        return isinstance(other, Chain) and self._items == other._items

    def __hash__(self) -> int:
        return hash(self._items)

    def __repr__(self) -> str:
        return "Chain(%r)" % (self._items,)

    def __add__(self, other: Union["Chain", Item]) -> "Chain":
        if isinstance(other, Chain):
            return Chain(self._items + other._items)
        return Chain(self._items + (other,))

    def append(self, item: Item) -> "Chain":
        """A new chain with item added at the end."""
        return Chain(self._items + (item,))

    # --- serialization ---

    def render(self, form: Form = Form.CANONICAL) -> str:
        """The single-string form: elements joined with '#'."""
        return "#".join(item.render(form) for item in self._items)

    def __str__(self) -> str:
        return self.render()

    def to_json_list(self, form: Form = Form.CANONICAL) -> List[str]:
        """The JSON-array representation (README section 3): one string per element."""
        return [item.render(form) for item in self._items]

    def dumps_json_list(self, form: Form = Form.BRIEF) -> str:
        return json.dumps(self.to_json_list(form))

    def to_dict(self) -> Dict[str, Any]:
        """The detailed structure printed by `unipath resolve --json`."""
        from thirdparty.unipath import render

        return {
            "canonical": self.render(Form.CANONICAL),
            "brief": self.render(Form.BRIEF),
            "elements": [render.item_dict(item) for item in self._items],
        }

    # --- checks and transformations ---

    def validate(self):
        """Problems found by checking the chain against README section 2 (a list)."""
        from thirdparty.unipath import validate

        return validate.check(self)

    def require_valid(self) -> "Chain":
        """Raise ValueError on the first error-level problem, else return self."""
        for problem in self.validate():
            if problem.severity == "error":
                raise ValueError("element %d: %s" % (problem.index, problem.message))
        return self

    def canonicalize(self) -> "Chain":
        """Write every defaulted selecting filter explicitly (README section 4)."""
        from thirdparty.unipath import registry

        out: List[Item] = []
        for item in self._items:
            if isinstance(item, Element):
                driver = registry.lookup(item.type.value, item.driver)
                if driver is not None:
                    have = {f.key for f in item.filters}
                    for key, value in driver.defaults:
                        if key not in have and key.startswith("id."):
                            item = item.with_filter(key, value, "registry")
            out.append(item)
        return Chain(out)
