#!/usr/bin/env python3
"""Shows what was built here and is not in dist/: where it is, how old it is, and whether what it is made from is newer. It builds nothing.

    tools/show_built.py [--missing]      also what was not built

tools/built.txt has a line for each thing: the files (a pattern), what it is, and the files and folders that it is made from, with | between
them. For a build of cargo, cargo's own list of files counts instead. Of folders, only what git takes counts. Each repository has a copy of this file.
"""

import glob
import os
import subprocess
import sys
import time

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
_NEWEST = {}


def newest(source):
    """(time, name) of the file in a folder that was changed last."""
    if source not in _NEWEST:
        path = os.path.join(ROOT, source)
        if os.path.isdir(path):
            r = subprocess.run(["git", "-C", path, "ls-files", "-co", "--exclude-standard"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
            files = [os.path.join(path, n) for n in r.stdout.splitlines()]
        else:
            files = [path]
        _NEWEST[source] = max(((os.path.getmtime(f), os.path.relpath(f, ROOT)) for f in files if os.path.isfile(f)), default=(0, ""))
    return _NEWEST[source]


def of_cargo(file):
    """The same for one build of cargo, which writes beside it which files it was made from."""
    listed = os.path.splitext(file)[0] + ".d"
    if not os.path.exists(listed):
        return None
    with open(listed, encoding="utf-8") as f:
        files = f.readline().split(": ", 1)[-1].replace("\\ ", "\0").split()
    files = [n.replace("\0", " ") for n in files]
    return max(((os.path.getmtime(n), os.path.relpath(n, ROOT)) for n in files if os.path.exists(n)), default=None)


def older(file, sources):
    """The file that is newer than a build, or an empty text."""
    when, name = of_cargo(file) or max(newest(s) for s in sources.split())
    return name if when > os.path.getmtime(file) else ""


def age(seconds):
    for n, unit in ((86400, "day"), (3600, "hour"), (60, "minute")):
        if seconds >= n:
            return "%d %s%s" % (seconds // n, unit, "s" if seconds >= 2 * n else "")
    return "now"


def size(n):
    return "%.1f MB" % (n / 1e6) if n >= 1e5 else "%.0f kB" % (n / 1e3)


def main(argv):
    if argv not in ([], ["--missing"]):
        print(__doc__)
        return 2
    rows = []
    with open(os.path.join(ROOT, "tools", "built.txt"), encoding="utf-8") as f:
        lines = [line.strip() for line in f if line.strip() and not line.startswith("#")]
    for line in lines:
        pattern, what, sources = (x.strip() for x in line.split("|"))
        files = [f for f in glob.glob(os.path.join(ROOT, pattern)) if os.path.isfile(f)]
        if not files:
            if argv:
                rows.append((pattern, what, "", "", "not built"))
            continue
        made = min(os.path.getmtime(f) for f in files)
        late = next(filter(None, (older(f, sources) for f in files)), "")
        rows.append((pattern, what + (" (%d files)" % len(files) if len(files) > 1 else ""), size(sum(map(os.path.getsize, files))), age(time.time() - made), "older than " + late if late else ""))
    if not rows:
        print("nothing was built")
        return 0
    widths = [max(len(r[i]) for r in rows) for i in range(4)]
    for r in rows:
        print("  ".join([r[0].ljust(widths[0]), r[1].ljust(widths[1]), r[2].rjust(widths[2]), r[3].rjust(widths[3]), r[4]]).rstrip())
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
