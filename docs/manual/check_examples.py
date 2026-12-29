#!/usr/bin/env python3
"""Runs the commands in the chapters of this manual and compares what they print with the text: check_examples.py [CHAPTER.md ...]

A ```console block has commands after `$ ` and their output. A line `...` stands for any number of lines. Each chapter runs in an empty
folder with the files that its folder and the ones named by `<!-- files from: NAME -->` have or make. Needs nothing but this repository;
`unipath-go` is golang/dist, and what uses it is skipped if it isn't built. For a chapter that needs something else, the message says what.
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
GO = REPO / "golang/dist/unipath-linux-glibc-amd64"
BLOCK = re.compile(r"^```(console|python)[^\n]*\n(.*?)^```$", re.S | re.M)
INODE = re.compile(r"is\.inode(=| +)\d+ *")  # the file system hands it out as it likes


def same(expected, got):
    lines = [INODE.sub(r"is.inode\1N", line) for line in expected]
    pattern = "".join(r"(?:.*\n)*?" if line.strip() == "..." else re.escape(line.rstrip()) + "\n" for line in lines)
    return re.fullmatch(pattern, "".join(INODE.sub(r"is.inode\1N", line).rstrip() + "\n" for line in got.splitlines())) is not None


def check(chapter):
    text = chapter.read_text(encoding="utf-8")
    out, ran, wrong, skipped = [], 0, 0, 0
    with tempfile.TemporaryDirectory() as work:
        for name in (chapter.stem, *re.findall(r"^<!-- files from: (\S+) -->$", text, re.M)):
            folder = chapter.parent / name
            if (folder / "make_files.py").exists():
                subprocess.run([sys.executable, folder / "make_files.py", work], check=True, stdout=subprocess.DEVNULL)
            for script in folder.glob("*"):
                if script.is_file() and script.name != "make_files.py":
                    shutil.copy(script, work)
        programs = Path(work) / ".bin"
        programs.mkdir()
        (programs / "unipath").write_text('#!/bin/sh\nexec "%s" -m thirdparty.unipath "$@"\n' % sys.executable)
        (programs / "unipath").chmod(0o755)
        if GO.exists():
            (programs / "unipath-go").symlink_to(GO)
        env = {**os.environ, "PATH": "%s:%s" % (programs, os.environ["PATH"]), "PYTHONPATH": str(REPO / "python/src"),
               "PYTHONDONTWRITEBYTECODE": "1", "UNIPATH": str(REPO)}
        for language, body in BLOCK.findall(text):
            if language == "python":
                name, _, code = body.partition("\n")
                m = re.fullmatch(r"# (\S+\.py)", name)
                if not m:
                    continue
                file = chapter.parent / chapter.stem / m[1]
                if not file.exists():
                    (Path(work) / m[1]).write_text(code.lstrip("\n"))
                elif not same(code.strip("\n").splitlines(), file.read_text()):
                    wrong += 1
                    out.append("%s: the listing of %s is not the file" % (chapter.name, m[1]))
                continue
            for command, _, expected in (part.partition("\n") for part in re.split(r"^\$ ", body, flags=re.M)[1:]):
                if re.search(r"unipath-go|UNIPATH_GO_BIN|\bgo\.txt", command) and not GO.exists():
                    skipped += 1
                    continue
                ran += 1
                r = subprocess.run(["bash", "-c", command], cwd=work, env=env, text=True, errors="replace", timeout=60,
                                   stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
                if not same(expected.splitlines(), r.stdout):
                    wrong += 1
                    out.append("%s: $ %s\n--- in the chapter\n%s--- printed\n%s" % (chapter.name, command, expected, r.stdout))
    print("\n".join([*out, "%s: %d checked, %d different, %d skipped" % (chapter.name, ran, wrong, skipped)]))
    return wrong


if __name__ == "__main__":
    chapters = [Path(a).resolve() for a in sys.argv[1:]] or sorted((HERE / "chapters").glob("*.md"))
    with ThreadPoolExecutor(8) as pool:
        sys.exit(1 if sum(pool.map(check, chapters)) else 0)
