"""Check a chain against the valid transitions of README section 2.

Not run implicitly: resolve must be able to print partial chains. Call
Chain.validate() or Chain.require_valid() when you want the check.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional

from thirdparty.unipath import registry, selectors
from thirdparty.unipath.model import Anchor, Chain, Element


@dataclass(frozen=True)
class Problem:
    index: int
    severity: str  # "error" or "info"
    message: str


def check(chain: Chain) -> List[Problem]:
    problems: List[Problem] = []
    items = list(chain)
    # The type of data leaving the previous element; None when unknown (after an anchor).
    flowing: Optional[str] = None
    for index, item in enumerate(items):
        last = index == len(items) - 1
        if isinstance(item, Anchor):
            if index != 0:
                problems.append(
                    Problem(index, "error", "an anchor can only be first (it replaces everything before it)")
                )
            flowing = None
            continue
        driver = _find_driver(item, index, problems)
        if item.type.value == "dev" and item.driver == registry.UNKNOWN:
            problems.append(Problem(index, "error", "a step is missing here: the chain is not complete"))
        if item.type.value == "dev" and item.name != "":
            problems.append(Problem(index, "error", "a device element always has the path '/'"))
        if item.type.value == "ns" and not last and item.name == "":
            problems.append(
                Problem(index, "error", "an ns element in the middle needs a non-root path to select data")
            )
        bad = selectors.check_selector(item)
        if bad:
            problems.append(Problem(index, "error", bad))
        _check_input(item, driver, index, flowing, problems)
        flowing = item.type.value
        if flowing == "ns":
            flowing = "dat"  # the path on an ns selects data for the next element (implicit select)
    return problems


def _find_driver(item: Element, index: int, problems: List[Problem]) -> Optional[registry.Driver]:
    if item.driver == "":
        return None
    driver = registry.lookup(item.type.value, item.driver)
    if driver is None:
        others = registry.find_by_name(item.driver)
        if others:
            problems.append(
                Problem(
                    index,
                    "error",
                    "driver %r is a %s driver, not %s" % (item.driver, others[0].type, item.type.value),
                )
            )
        else:
            problems.append(
                Problem(
                    index,
                    "info",
                    "driver %r is not registered; its transitions are not checked" % item.driver,
                )
            )
    return driver


def _check_input(
    item: Element,
    driver: Optional[registry.Driver],
    index: int,
    flowing: Optional[str],
    problems: List[Problem],
) -> None:
    if item.driver == "":  # bare dat: consumes a stream
        accepts = ("dat",)
        is_root = False
    elif driver is None:
        return
    else:
        accepts = driver.input_types
        is_root = driver.is_root
    if index == 0:
        if not is_root:
            problems.append(
                Problem(
                    index, "error", "a chain must start at a root device, a remote namespace or an anchor"
                )
            )
        return
    if is_root:
        problems.append(Problem(index, "error", "%s is a root and can only be first" % item.driver))
    elif flowing is not None and flowing not in accepts:
        problems.append(
            Problem(
                index,
                "error",
                "%s cannot take %s as input (accepts: %s)"
                % (item.driver or "dat", flowing, ", ".join(accepts)),
            )
        )
