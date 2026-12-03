"""Universal path grammar: build, parse and resolve unipaths.

Only the names listed in __all__ are covered by compatibility promises.
See the grammar in README.md at the root of the repository.
"""

from thirdparty.unipath._version import __version__
from thirdparty.unipath.build import anchor, dat, dev, native, ns
from thirdparty.unipath.model import Anchor, Chain, Element, ElementType, Filter, Form, Param
from thirdparty.unipath.parse import ParseError, parse_chain, parse_element, parse_elements, parse_json
from thirdparty.unipath.resolve import ResolveOptions, ResolveResult, resolve_path

__all__ = [
    "__version__",
    "Anchor", "Chain", "Element", "ElementType", "Filter", "Form", "Param",
    "dev", "ns", "dat", "native", "anchor",
    "ParseError", "parse_chain", "parse_element", "parse_elements", "parse_json",
    "ResolveOptions", "ResolveResult", "resolve_path",
]  # fmt: skip
