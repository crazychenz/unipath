"""`unipath index`: a stub until media indexing exists."""

from __future__ import annotations

from typing import IO, List

HELP = """usage: unipath index [args]

Index media (archives, disc images, compressed streams, buckets) and produce unipath
references. This command is not implemented yet.
"""


def run(args: List[str], stdout: IO[str], stderr: IO[str], make_prober) -> int:
    if args in (["--help"], ["-h"]):
        stdout.write(HELP)
        return 0
    stderr.write("unipath index: not implemented yet\n")
    return 1
