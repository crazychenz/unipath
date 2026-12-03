"""The `unipath` command line."""

from __future__ import annotations

import sys
from typing import Callable, IO, Optional, Sequence

from thirdparty.unipath.cli.commands import run
from thirdparty.unipath.resolve import ResolveOptions, new_prober


def main(
    argv: Optional[Sequence[str]] = None,
    stdout: Optional[IO[str]] = None,
    stderr: Optional[IO[str]] = None,
    make_prober: Callable[[ResolveOptions], object] = new_prober,
) -> int:
    """Run the command line and return the exit status.

    stdout, stderr and make_prober can be replaced (tests do) to run without a terminal
    or without touching the real system."""
    args = list(sys.argv[1:] if argv is None else argv)
    if stdout is None:
        stdout = sys.stdout
        # JSON output can carry any file name; do not fail on a legacy console code page.
        if hasattr(stdout, "reconfigure"):
            stdout.reconfigure(encoding="utf-8", errors="replace")
    return run(args, stdout, stderr or sys.stderr, make_prober)


__all__ = ["main"]
