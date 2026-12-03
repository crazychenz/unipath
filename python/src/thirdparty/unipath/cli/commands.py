"""The subcommand table and the top-level usage (Go: cmd/unipath/commands.go)."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from typing import Callable, IO, List, Optional

from thirdparty.unipath._version import __version__
from thirdparty.unipath.cli import index_cmd, resolve_cmd


class ExitRequested(Exception):
    """Raised by the parser instead of calling sys.exit()."""

    def __init__(self, status: int) -> None:
        super().__init__(status)
        self.status = status


class Parser(argparse.ArgumentParser):
    """An ArgumentParser that writes to the given streams and never exits the process.

    A usage error returns status 1 (argparse's own 2 would collide with the "partial
    chain" status), and help goes to stdout, as in the Go tool."""

    def __init__(self, out: IO[str], err: IO[str], **kwargs) -> None:
        super().__init__(allow_abbrev=False, **kwargs)
        self.out = out
        self.err = err

    def print_help(self, file: Optional[IO[str]] = None) -> None:
        (file or self.out).write(self.format_help())

    def error(self, message: str):
        self.err.write("%s: %s\n" % (self.prog, message))
        self.err.write("Run '%s --help' for usage.\n" % self.prog)
        raise ExitRequested(1)

    def exit(self, status: int = 0, message: Optional[str] = None):
        if message:
            self.err.write(message)
        raise ExitRequested(status)


@dataclass
class Command:
    name: str
    summary: str
    run: Callable[..., int]  # run(args, stdout, stderr, make_prober)


COMMANDS: List[Command] = [
    Command("resolve", "translate paths on this system into unipaths", resolve_cmd.run),
    Command("index", "index media and produce unipath references (not implemented yet)", index_cmd.run),
]


def find_command(name: str) -> Optional[Command]:
    for command in COMMANDS:
        if command.name == name:
            return command
    return None


def top_usage(out: IO[str]) -> None:
    out.write("usage: unipath <command> [flags] [args]\n\ncommands:\n")
    for command in sorted(COMMANDS, key=lambda c: c.name):
        out.write("  %-10s %s\n" % (command.name, command.summary))
    out.write("  help       show help for a command (unipath help resolve)\n")
    out.write("\nflags:\n  -V, --version   print the version and exit\n  -h, --help      show this help\n")
    out.write("\nRun 'unipath <command> --help' for the flags of a command.\n")


def run(args: List[str], stdout: IO[str], stderr: IO[str], make_prober) -> int:
    if not args:
        top_usage(stderr)
        return 1
    first = args[0]
    if first in ("-h", "--help"):
        top_usage(stdout)
        return 0
    if first in ("-V", "--version"):
        stdout.write("unipath %s\n" % __version__)
        return 0
    if first == "help":
        if len(args) == 1:
            top_usage(stdout)
            return 0
        command = find_command(args[1])
        if command is None:
            stderr.write("unipath: unknown command %r\n" % args[1])
            top_usage(stderr)
            return 1
        return command.run(["--help"], stdout, stderr, make_prober)
    command = find_command(first)
    if command is None:
        stderr.write("unipath: unknown command %r\n\n" % first)
        top_usage(stderr)
        return 1
    return command.run(args[1:], stdout, stderr, make_prober)
