# Building unipath

On April 26, 1956, a ship called the *Ideal X* left Newark for Houston with 58 metal boxes on her deck. Until then, cargo had been loaded piece by piece, by hand: sacks, barrels, crates, each of a different shape. The boxes were loaded by crane, one every seven minutes, and nobody at the dock needed to know what was in them.

Software has the same trouble with docks. A program that builds on the computer of its author needs just the right compiler, and your computer has another one. So the Go version of unipath is built inside a box that brings its own.

The other two versions travel lighter. One of them doesn't need to be built at all.

> **The question.** unipath exists in Go, Python and Rust. How do you build each of them, and how do you know which version you're running afterwards?

## What you need

| Version | To use it from source | To build something to hand out |
| --- | --- | --- |
| Python | Python 3.9 or later | the package `build` |
| Go | Docker | Docker |
| Rust | Rust, installed with `rustup` | the same |

Start with Python. It does the most, and it's ready when you are.

## Python: nothing to build

In the folder `python`:

```text
PYTHONPATH=src python3 -m thirdparty.unipath --version
```

That's all. There are no dependencies and no compiled parts. To have the command `unipath` everywhere, install the folder, in a virtual environment if you like:

```text
pip install -e .
```

With `-e`, the installed command uses your source folder, so a change in the code is there at the next start.

For others, make a **wheel**, a file that `pip` can install:

```text
pip install build
python3 -m build
```

In `dist` there's now a wheel of about 50 KB and an archive with the source. The wheel's name ends in `py3-none-any`: any Python 3, no compiled code, any system. One file is enough for everybody.

**A file that must not exist.** The package lives in `thirdparty`, a folder that it shares with pparse and yannt. For Python, a folder can belong to several packages only if none of them puts an `__init__.py` into it. If your editor offers to create one there, decline. pparse and yannt would vanish from every program that uses them together with unipath, and a test makes sure that you notice.

## Go: in a box

In the folder `golang`:

```text
scripts/build.sh test       check the code and run the tests
scripts/build.sh release    make the programs, in dist/
scripts/build.sh smoke      start them on two kinds of Linux
scripts/build.sh check      compile for ten other systems, run nothing
```

You don't need Go. Each step runs in a container with a certain version of it, `golang:1.26-bookworm`. The first run has to download that, more than a gigabyte on disk. After that, a release takes some ten seconds.

`dist` then has three files:

```text
unipath-linux-glibc-amd64
unipath-linux-musl-amd64
unipath-windows-amd64.exe
```

The first two are the same file under two names. Most programs for Linux need a C library, and there are two common ones that don't mix, glibc and musl. This program is built to need neither. The two names are there so that nobody has to know that, and `smoke` starts it on a system of each kind to prove it.

That's the reason why there's a Go version. You can copy this one file to a computer that has nothing, and it runs.

**Two tests fail in the box.** The box contains the folder `golang`, and nothing else from the repository. Two tests read the examples that all three versions share, and those are outside:

```text
--- FAIL: TestSharedCorpus (0.00s)
    corpus_test.go:45: open ../../../testdata/corpus.json: no such file or directory
```

Your change didn't do that. Until the script is fixed, hand the whole repository to the container. From its top folder:

```text
docker run --rm --user "$(id -u):$(id -g)" \
    -v "$PWD:/src" -w /src/golang \
    -e HOME=/tmp -e CGO_ENABLED=0 -e GOFLAGS=-buildvcs=false \
    golang:1.26-bookworm go test ./...
```

Then every test passes. This matters more than it seems, because a release runs the same script and stops when a test fails.

## Rust: a part for other programs

In the folder `rust`:

```text
cargo test
```

There's no command here, only a library. A program that wants it names the folder in its `Cargo.toml`. It has no dependencies, and it doesn't even need an operating system. This builds it for a WebAssembly module that has none:

```text
cargo build --release --target wasm32v1-none
```

If you've changed something, run that as well. A line that asks for a file or a clock compiles on your computer and fails here. The `rust-toolchain.toml` in the folder names the version of Rust and this target, and `rustup` fetches both.

## Which one am I running?

A program that somebody copied to a USB stick last year doesn't come with a source tree. All it can tell you is its version, so that had better be true. The script for Go is strict about it. This is what the program says when it's built in three different situations:

| Built from | `unipath --version` |
| --- | --- |
| the commit with the tag `v0.1.1`, nothing changed | `unipath 0.1.1` |
| any other commit | `unipath 0.1.1+c01f19e` |
| any commit, with changes that aren't committed | `unipath 0.1.1+c01f19e.dirty` |

Only the first is a release. The letters after the plus sign are the commit, so you can get exactly this source again. With `.dirty` you can't. Nobody knows what was in it.

Make it a habit to ask, before you compare Python with Go:

```text
golang/dist/unipath-linux-glibc-amd64 --version
```

Nothing builds `dist` again when the source changes. If the commit isn't the one you're on, you're testing against the past.

> **Rule.** A build has to be able to say where it came from. If it can't be made again, it should say that, too.

## A release

The version is written down in two places, for Go in `golang/cmd/unipath/VERSION` and for Python in `python/src/thirdparty/unipath/_version.py`. They're released together, so they have to agree with each other and with the tag. A script checks that before anything is built:

```console
$ $UNIPATH/.github/scripts/check-version.sh v0.1.1
version ok: v0.1.1 (go 0.1.1, python 0.1.1)
$ $UNIPATH/.github/scripts/check-version.sh v0.1.2; echo "exit $?"
::error::branch v0.1.2 does not match golang/cmd/unipath/VERSION (expected v0.1.1)
exit 1
```

It doesn't look at the third place, `rust/Cargo.toml`. Change that one, too, and don't expect to be reminded.

Then a tag is all it takes:

```text
git tag v0.2.0
git push origin v0.2.0
```

GitHub does the rest. It builds the Go programs, runs the Python tests on six versions of Python, compares Python with Go, installs the wheel into an empty environment, and publishes the files with their checksums. The section on releases in the README has the details, and a way to try all of it without publishing anything.

A name with a hyphen, like `v0.2.0-rc1`, becomes a preliminary release. In the Python file it's spelled `0.2.0rc1`, since Python has its own rules for versions. The script knows that.

## When it goes wrong

| You see | It means |
| --- | --- |
| No module named 'thirdparty' | `PYTHONPATH=src` is missing, or you're not in `python` |
| a complaint about permission and the Docker socket | your user may not use Docker |
| open ../../../testdata/corpus.json | the container doesn't see the whole repository; see above |
| `OK (skipped=7)` | Python wasn't compared with Go: name the program in `UNIPATH_GO_BIN` |
| Go and Python differ, and you've changed neither | an old program in `dist` |

The comparison itself, and what it's good for, is in [Three programs, one answer](dev-testing.md).

## Summary

Python runs from the source and becomes one small wheel for all systems. Go is built in a container, so you need Docker and no Go, and the result is one file that needs nothing. Rust is a library, and should be built once for a system without a system. Ask every program for its version before you trust a comparison. The version of a release is in two files that are checked and in one that isn't.

Now you have programs that run, and you know which ones they are. Next, we follow one of them down to the disk.

## Try it

1. Build the Go program, change one character in a comment, and build again. What does `--version` say each time?
2. Put an empty `__init__.py` into `python/src/thirdparty` and run the tests. Which one fails? Then remove it.
3. Why does `check` compile for a 32-bit system, if no program is published for one? *(It's cheap, and code that puts a large file size into a 32-bit number shows up there.)*
