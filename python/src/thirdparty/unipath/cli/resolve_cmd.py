"""`unipath resolve`: flags, output modes and exit status (Go: cmd/unipath/resolve.go)."""

from __future__ import annotations

import argparse
import json
from typing import Any, Dict, IO, List

from thirdparty.unipath import hashing
from thirdparty.unipath.cli import commands
from thirdparty.unipath.model import Form
from thirdparty.unipath.render import item_dict
from thirdparty.unipath.resolve import ResolveOptions, ResolveResult

USAGE = """usage: unipath resolve [flags] path...

Translate each path into a unipath (best effort) and print it, one per line.
Facts that cannot be established are omitted, never guessed, and reported on stderr.

flags:
"""

EXIT_NOTE = """
exit status: 0 every chain complete; 2 some chain is partial (it does not start
at a root, so it is not a valid unipath); 1 usage error, unreadable path, or
a warning under --strict.
"""


def _build_parser(stdout: IO[str], stderr: IO[str]) -> commands.Parser:
    parser = commands.Parser(
        stdout, stderr, prog="unipath resolve", usage=argparse.SUPPRESS, add_help=False, epilog=EXIT_NOTE,
        formatter_class=argparse.RawDescriptionHelpFormatter,
        description=USAGE.split("\n\nflags:")[0],
    )  # fmt: skip
    add = parser.add_argument
    add("-b", "--brief", action="store_true", help="print brief form instead of canonical form")
    add("-j", "--json", action="store_true", help="print a JSON array with one result per path")
    add("-l", "--lines", action="store_true", help="print one element per line")
    add("--hash", default="sha256", metavar="A,B",
        help="comma-separated hash algorithms (%s)" % ", ".join(hashing.names()))  # fmt: skip
    add("-n", "--no-hash", action="store_true", help="do not hash file contents")
    add("--max-bytes", type=int, default=0, metavar="N",
        help="skip hashing files larger than this many bytes (0 = no limit)")  # fmt: skip
    add("-P", "--no-follow", action="store_true", help="do not resolve a final symlink; name the link itself")
    add("-s", "--strict", action="store_true", help="treat any warning as an error (exit status 1)")
    add("-v", "--verbose", action="store_true", help="also print informational diagnostics")
    add("-h", "--help", action="help", help="show this help")
    add("--sysroot", default="", help=argparse.SUPPRESS)
    add("paths", nargs="*", metavar="path", help=argparse.SUPPRESS)
    return parser


def _clean(text: str) -> str:
    """Valid UTF-8 for JSON: bytes that are not UTF-8 become U+FFFD, as Go's encoder does."""
    return text.encode("utf-8", "surrogateescape").decode("utf-8", "replace")


def _json_result(res: ResolveResult) -> Dict[str, Any]:
    chain = res.chain
    out: Dict[str, Any] = {"input": _clean(res.input)}
    if res.real_path:
        out["real_path"] = _clean(res.real_path)
    if res.kind:
        out["kind"] = res.kind
    out["complete"] = not res.partial
    if res.elements:
        out["canonical"] = chain.render(Form.CANONICAL)
        out["brief"] = chain.render(Form.BRIEF)
        out["elements"] = [item_dict(e) for e in res.elements]
    if res.diags:
        out["diagnostics"] = [{"level": d.level, "msg": _clean(d.msg)} for d in res.diags]
    return out


def run(args: List[str], stdout: IO[str], stderr: IO[str], make_prober) -> int:
    parser = _build_parser(stdout, stderr)
    # "--" ends flag parsing. argparse handles it differently from one Python version
    # to the next when flags and paths are mixed, so split there ourselves.
    after_dashes: List[str] = []
    if "--" in args:
        cut = args.index("--")
        args, after_dashes = args[:cut], args[cut + 1 :]
    try:
        # Intermixed parsing lets flags follow the paths, like GNU tools.
        opts = parser.parse_intermixed_args(args)
    except commands.ExitRequested as stop:
        return stop.status
    opts.paths = opts.paths + after_dashes
    if not opts.paths:
        stderr.write(USAGE + parser.format_help().split("\n\n", 1)[-1])
        return 1
    try:
        algorithms = hashing.validate(opts.hash.split(","))
        if not algorithms and not opts.no_hash:
            raise ValueError("no hash algorithm given")
    except ValueError as err:
        stderr.write("unipath resolve: %s\n" % err)
        return 1

    prober = make_prober(
        ResolveOptions(
            no_follow=opts.no_follow, hash=tuple(algorithms), no_hash=opts.no_hash,
            max_bytes=opts.max_bytes, sysroot=opts.sysroot,
        )
    )  # fmt: skip
    form = Form.BRIEF if opts.brief else Form.CANONICAL
    json_out: List[Dict[str, Any]] = []
    status = 0

    def bump(code: int) -> None:
        nonlocal status
        if code == 1 or (code == 2 and status == 0):  # 1 (error) outranks 2 (partial)
            status = code

    for path in opts.paths:
        try:
            res = prober.probe(path)
        except Exception as err:  # noqa: BLE001 - any failure to resolve is reported per path
            bump(1)
            if opts.json:
                json_out.append({"input": _clean(path), "complete": False, "error": _clean(str(err))})
            else:
                stderr.write("unipath: %s: %s\n" % (path, err))
            continue
        if res.partial:
            bump(2)
        if opts.strict and any(d.level == "warn" for d in res.diags):
            bump(1)
        if opts.json:
            json_out.append(_json_result(res))
            continue
        for diag in res.diags:
            if diag.level == "warn" or opts.verbose:
                stderr.write("unipath: %s: %s: %s\n" % (path, diag.level, diag.msg))
        if res.partial:
            stderr.write("unipath: %s: partial: the chain below does not start at a root\n" % path)
        if opts.lines:
            for element in res.elements:
                stdout.write(element.render(form) + "\n")
        else:
            stdout.write(res.chain.render(form) + "\n")
    if opts.json:
        stdout.write(json.dumps(json_out, indent=2, ensure_ascii=False) + "\n")
    return status
