"""Resolve a local path into a unipath chain (the behavior of the Go `unipath resolve`)."""

from __future__ import annotations

import sys
from typing import Optional

from thirdparty.unipath.resolve.common import (
    Diag,
    ResolveError,
    ResolveOptions,
    ResolveResult,
)


def new_prober(options: Optional[ResolveOptions] = None):
    """A prober for the running platform. Its probe(path) returns a ResolveResult."""
    options = options or ResolveOptions()
    if sys.platform.startswith("linux"):
        from thirdparty.unipath.resolve.linux import LinuxProber

        return LinuxProber.for_system(options)
    if sys.platform == "win32":
        from thirdparty.unipath.resolve.windows_api import WindowsProber

        return WindowsProber(options)
    from thirdparty.unipath.resolve.stub import StubProber

    return StubProber(options)


def resolve_path(path: str, options: Optional[ResolveOptions] = None) -> ResolveResult:
    """Translate a path on this system into a unipath (best effort)."""
    return new_prober(options).probe(path)


__all__ = ["Diag", "ResolveError", "ResolveOptions", "ResolveResult", "new_prober", "resolve_path"]
