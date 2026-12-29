#!/usr/bin/env python3
"""Sets the version of this repository in every file that has it. It only edits files: commit, tag and push yourself.

    tools/bump_version.py major|minor|patch [--dry-run]
    tools/bump_version.py VERSION [--dry-run]              0.3.2, or as three numbers: 0 3 2
    tools/bump_version.py                                  shows the version, and where it is

The files are listed in tools/versions.txt. major, minor and patch need them to agree; an explicit VERSION sets all of them.
--dry-run prints the changes and makes none. Each repository has a copy of this file.
"""

import os
import re
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
NUMBER = r"\d+\.\d+\.\d+"


class Problem(Exception):
    pass


def places():
    """(file, crate or None) for each line of versions.txt."""
    with open(os.path.join(ROOT, "tools", "versions.txt"), encoding="utf-8") as f:
        lines = [line.split("#")[0].split() for line in f]
    return [(words[0], words[1] if words[1:] else None) for words in lines if words]


def pattern(file, crate):
    """What finds the version in a file, in its second group."""
    if crate:  # a Cargo.lock has those of all crates
        return r'(^name = "%s"\nversion = ")(%s)(")' % (re.escape(crate), NUMBER)
    if file.endswith(".json"):
        return r'(^\s*"version": ")(%s)(")' % NUMBER
    if file.endswith((".toml", ".py")):
        return r'(^(?:version|VERSION|__version__) = ")(%s)(")' % NUMBER
    return r"(\A)(%s)(\n?\Z)" % NUMBER


def read():
    """[(file, crate, text, match)]"""
    out = []
    for file, crate in places():
        # newline="" keeps the ends of lines as they are.
        with open(os.path.join(ROOT, file), encoding="utf-8", newline="") as f:
            text = f.read()
        found = re.search(pattern(file, crate), text, re.M if crate or "." in os.path.basename(file) else 0)
        if not found:
            raise Problem("%s has no version%s" % (file, " of " + crate if crate else ""))
        out.append((file, crate, text, found))
    return out


def new_version(words, there):
    if len(words) == 1 and words[0] in ("major", "minor", "patch"):
        if len(there) > 1:
            raise Problem("the files disagree: %s. Give the version: tools/bump_version.py 1.2.3" % ", ".join(sorted(there)))
        major, minor, patch = map(int, next(iter(there)).split("."))
        return {"major": "%d.0.0" % (major + 1), "minor": "%d.%d.0" % (major, minor + 1), "patch": "%d.%d.%d" % (major, minor, patch + 1)}[words[0]]
    version = ".".join(words)
    if not re.fullmatch(r"(0|[1-9]\d*)(\.(0|[1-9]\d*)){2}", version):
        raise Problem("a version is three numbers, such as 0.3.2 or 0 3 2, or one of major, minor and patch; not %s" % " ".join(words))
    return version


def main(argv):
    words = [a for a in argv if a != "--dry-run"]
    if any(a.startswith("-") for a in words):
        print(__doc__)
        return 0 if set(words) <= {"-h", "--help"} else 2
    found = read()
    there = {m[2] for _, _, _, m in found}
    version = new_version(words, there) if words else None
    for file, crate, _, m in found:
        print("%-44s %s%s" % (file + (" (%s)" % crate if crate else ""), m[2], " -> " + version if version else ""))
    if not version:
        if len(there) > 1:
            raise Problem("the files disagree")
        return 0
    if "--dry-run" in argv:
        print("Nothing was changed.")
        return 0
    # One at a time and from the file again, as a Cargo.lock can be there twice, for two crates.
    for file, crate, _, _ in found:
        path = os.path.join(ROOT, file)
        with open(path, encoding="utf-8", newline="") as f:
            text = f.read()
        m = re.search(pattern(file, crate), text, re.M if crate or "." in os.path.basename(file) else 0)
        with open(path, "w", encoding="utf-8", newline="") as f:
            f.write(text[: m.start(2)] + version + text[m.end(2) :])
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except (Problem, OSError) as e:
        sys.exit("error: %s" % e)
