"""The prober for platforms with no implementation yet."""

from __future__ import annotations

import platform
import sys

from thirdparty.unipath.resolve.common import ResolveError, ResolveOptions, ResolveResult


class StubProber:
    def __init__(self, options: ResolveOptions) -> None:
        self.options = options

    def probe(self, path: str) -> ResolveResult:
        raise ResolveError(
            "unsupported platform %s/%s: unipath can probe linux and windows only"
            % (sys.platform, platform.machine())
        )
