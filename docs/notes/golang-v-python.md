# Go and Python implementations: differences

Status: the Python implementation exists. "Implemented" means written and covered by the tests in `python/tests/`; the Windows rows are not run on Windows. "Intended" entries are deliberate differences. See section 10 for what was actually verified.

Parity target: for the same system and arguments, `unipath resolve` prints the same canonical string, brief string, `--lines` output and JSON structure, and exits with the same status. Help text, error wording and diagnostic wording are not part of that promise.

## 1. Scope

| Area | Go | Python |
|---|---|---|
| Render canonical and brief form | yes | yes |
| Parse unipath strings, JSON arrays, shell arguments | no (the tool only produces) | **intended:** yes |
| Programmatic builders (`dev()`, `ns()`, ...) | internal types only | **intended:** public API |
| Chain validation against README §2 | no | **intended:** explicit `chain.validate()`, never run by `resolve`; checks transitions, roots, anchors, mid-chain paths and device paths, but not filter keys (no driver declares its known keys yet) |
| Authority parsing | not parsed | only native schemes have an authority; for every other element `//` after the colon is the delimiter plus a name that starts with `/` (`ns+tar://etc/passwd` is name `/etc/passwd`) |
| Parse then render normalization | not applicable | the model stores decoded values, so rendering writes the minimal escaping of the renderer: `%3A` becomes `:` in a path, `%2F` becomes `/`, hex is upper case. This is stronger than the README's "decode unreserved characters only" rule, and equivalent for names, which are bytes |
| Anchors (`unipath://...`) | no | **intended:** build, render and parse only |
| `unipath resolve` | yes | yes |
| `unipath index` | no | **intended:** stub, prints "not implemented yet", exit 1 |
| Library use | internal packages only (`internal/`), not importable | **intended:** `import thirdparty.unipath` (namespace package `thirdparty`, PEP 420) |
| Registry plug-ins (entry points) | no | **intended:** `thirdparty.unipath.drivers` group; `thirdparty.unipath.indexers` reserved |
| Entity UUIDs, comparison, index | no | no (both: future) |

## 2. Distribution

| Area | Go | Python |
|---|---|---|
| Artifact | static binaries: linux glibc and musl, windows amd64 | pure-Python wheel and sdist, `pip install` |
| Run-time dependencies | none in the binary (`pflag`, `x/sys` compiled in) | none; standard library only |
| Build-time dependencies | Go toolchain in a pinned Docker image | `setuptools>=61` |
| Needs a runtime installed | no | yes, Python 3.9 or later |
| Platforms that run | Linux, Windows; others compile and report unsupported | same; others import and report unsupported |
| Version string | `VERSION` file, plus `+<sha>` and `.dirty` for development builds | `_version.py`; no commit suffix (implemented) |
| Release automation | GitHub workflow on tag `v*` | not planned yet; must use its own tag prefix |
| Docker image | `FROM scratch`, about 4 MB | none |
| Distribution name | `unipath` (binary) | **settled:** `thirdparty-unipath`, import name `thirdparty.unipath`, because `Unipath` already exists on PyPI; console script stays `unipath` |

## 3. Command line

| Area | Go (`pflag`) | Python (`argparse`) |
|---|---|---|
| Flags and subcommands | `resolve` with `-b -j -l -n -P -s -v`, `--hash`, `--max-bytes` | identical |
| Usage error exit status | 1 | 1 (**implemented:** `argparse` exits 2 by default, which would collide with "partial"; its `error()` is overridden) |
| Abbreviated long options | not accepted | not accepted (**implemented:** `allow_abbrev=False`) |
| Help text layout | pflag format | argparse format; differs in wording and wrapping |
| Help header (3.9 vs 3.10+) | n/a | argparse prints "optional arguments" on 3.9 and "options" on later versions |
| Flag order | `fl.SortFlags = false` (definition order) | argparse lists in definition order |
| Hidden flag | `--sysroot` | `--sysroot` |
| `--` ending flags | pflag | the arguments are split at the first `--` before `argparse` sees them, because `parse_intermixed_args` handles `--` differently on 3.9 and later versions (found by running the tests on 3.9) |
| Flags after paths | pflag | `parse_intermixed_args`; same behavior |
| Exit status | 0 / 1 / 2 as documented | same |
| `index` | unknown command (exit 1) | stub, exit 1 |

## 4. Text, bytes and encoding

| Area | Go | Python |
|---|---|---|
| Path representation | strings are raw bytes; any file name works | `str`; non-UTF-8 bytes are carried as surrogate escapes (`os.fsdecode` convention) and encoded back with `surrogateescape` (implemented) |
| Percent-encoding input | the bytes | the UTF-8 bytes of the string, surrogates mapped back to the original bytes |
| Sorting annotation keys | byte order of the Go strings | **implemented:** sort by encoded UTF-8 bytes, so order matches Go even for non-ASCII keys; Python's default code-point order is equal for valid UTF-8 but not for surrogates |
| Lower-casing (`sanitize` for unknown file-system names) | `strings.ToLower`, Unicode aware | **implemented:** ASCII-only lower-casing; every non-ASCII character becomes `-` anyway, so the difference can only show for a few characters whose Unicode lower-case form is ASCII (such as the Kelvin sign) |
| JSON output | `encoding/json`; invalid UTF-8 is replaced by U+FFFD; `SetEscapeHTML(false)` | `json.dumps(..., ensure_ascii=False)`; **implemented:** lone surrogates are replaced by U+FFFD before dumping so output is always valid UTF-8; `<`, `>` and `&` are not escaped in either |
| JSON indent and ending | two spaces, trailing newline | same |
| JSON line separators U+2028 and U+2029 | escaped by `encoding/json` | written as-is (`ensure_ascii=False`); only matters for file names containing them |
| JSON `omitempty` | struct tags | **implemented:** the same fields omitted when empty; `complete` always written |
| Terminal output encoding | bytes written as-is | text output is pure ASCII (every non-ASCII byte is percent-encoded), so it cannot fail on any console; JSON output switches stdout to UTF-8 with replacement |
| Splitting mountinfo lines | `strings.Fields` | `str.split()`; both split on Unicode white space, and mountinfo escapes white space inside fields |

## 5. Resolution of the target path

| Area | Go | Python |
|---|---|---|
| Symlink resolution | `filepath.EvalSymlinks` then `os.Stat` | `os.path.realpath` (non-strict, because `strict=` needs 3.10) then an explicit `os.stat`; same errors for a missing path (implemented) |
| `--no-follow` | resolve directory part, `Lstat` final component | same, with `os.lstat` |
| `Abs` on a relative path | `filepath.Abs` (uses the working directory, cleans the path) | `os.path.abspath` (same) |
| Modification time | `time.Time.Unix()` | `st_mtime_ns // 1_000_000_000`, never the float `st_mtime` (implemented) |
| FILETIME ticks | `uint64` arithmetic | Python integers; same value |
| Inode on Linux | `Stat_t.Ino` | `st_ino` |
| Inode on Windows | file index from `GetFileInformationByHandle` | **implemented:** the same, from the open handle through `ctypes`; `os.stat().st_ino` is not used, so both tools agree |
| Device numbers | `unix.Major`/`Minor` on `Rdev` | `os.major`/`os.minor` on `st_rdev` |
| Reading sysfs, udev, mountinfo | `fs.FS` rooted at `/` (or the sysroot) | a root directory path and `open()`; `--sysroot` prefixes it |
| Regular expressions for transport detection | RE2 | `re`, same patterns; they use no feature where the engines differ |

## 6. Hashing

| Area | Go | Python |
|---|---|---|
| md5, sha1, sha256, sha512 | `crypto/*` | `hashlib` with `usedforsecurity=False`; on a system whose OpenSSL build removes md5 (some FIPS configurations) Go still works and Python raises, which the tool reports as an unsupported algorithm (implemented) |
| crc32 | `hash/crc32` IEEE, hex of the big-endian sum | `zlib.crc32` masked to 32 bits, formatted `%08x`; same value |
| Buffer | 1 MiB `CopyBuffer` | 1 MiB `readinto` loop |
| Changed-while-hashing check | `Stat` before and after on the open handle; compares size and mtime | same (implemented) |
| Memory | fixed buffer | fixed buffer |
| Speed | native | the work runs in C inside `hashlib` and `zlib`; the Python loop only moves buffers |

## 7. Platform probing

| Area | Go | Python |
|---|---|---|
| Linux device stack | sysfs, udev data, GPT/MBR read from the disk, no helper programs | same logic, ported function for function (implemented); no helper programs |
| Reading partition tables | `encoding/binary`, `io.ReaderAt` | `struct` with explicit little-endian formats; reads from any seekable binary file (`io.BytesIO` in tests, the device node in use) |
| Windows API | `golang.org/x/sys/windows` | `ctypes` (`windll.kernel32`); response buffers decoded with `struct`, not `ctypes.Structure` overlays |
| Windows verification | compile-checked, logic unit-tested on Linux, not run on Windows | same limit |
| Other platforms | compiled stub reports "unsupported platform" | stub module reports the same |
| Cross-compile matrix | many architectures, compile-only | not applicable; pure Python runs wherever the interpreter does, and Python-version coverage replaces architecture coverage |
| Endianness | `encoding/binary` explicit | `struct` explicit |

## 8. Behavior that is deliberately the same

These are reproduced on purpose, including odd points, and the parity test (plan §9) covers them:

- Mount selection: longest mount-point prefix by path component, last wins on ties.
- btrfs and FUSE block devices with major 0 resolve through the mount source's device node.
- Brief form drops `type+` for any registered driver (Go's `SingleOutput` returns true for every registered driver, because the embedded registry has one output type per driver).
- A trailing bare `dat:` element carries `is.hash` and `is.size`; the `ns` element carries `is.inode` and `is.mtime`; with `--no-hash` or `--max-bytes` the `dat:` element keeps only `is.size`.
- Loop devices: the backing file is resolved without hashing, its trailing `dat:` is dropped, recursion is capped at 8, stacks at 16.
- Exit statuses and the rule that 1 outranks 2.
- Partial chains are printed, not discarded.
- Credentials: `cred.user` only, from the mount options; never a password.

## 9. Known limits shared by both

- No UUID derivation, comparison, anchored resolution or index.
- The Windows prober has not been run on Windows.
- Reading a partition table from a raw disk needs read permission on the device; without it `id.guid` is omitted and the chain keeps `id.index`.
- Native scheme codecs exist only for `smb` and `nfs` (Python additionally registers `s3`, `https`, `ftp` and `file` for parsing, without codecs).

## 10. Verified

- Python 3.9, 3.10, 3.11, 3.12, 3.13 and 3.14 (official `python:<version>-slim` images): the whole test suite passes on each.
- `UNIPATH_GO_BIN=golang/dist/unipath-linux-glibc-amd64`: the differential test passes on 3.9 and 3.14. It compares stdout and exit status in text, `--brief`, `--lines`, `--json`, `--no-hash`, `--hash md5,crc32,sha512` and `-P` modes over fake trees for GPT with udev, GPT read from the disk image, MBR on SATA, LUKS over a partition with LVM on top, a loop device over a file, tmpfs, CIFS, NFS, missing paths, odd characters in names, directories, empty files, symlinks and `--strict`/`--max-bytes`. Diagnostic wording on stderr and the error text inside JSON are excluded.
- Real system: `unipath resolve` on this machine prints the same canonical string as the Go binary for the same file.
- `pip install .` into a clean virtual environment creates the `unipath` command; the wheel contains no `thirdparty/__init__.py`, and `thirdparty.unipath` imports next to another `thirdparty.*` package.
- Not verified: Windows (logic is unit-tested, the `ctypes` layer has never run), macOS and BSD (stub only), the loop/md paths against a real kernel.

## 11. Changelog of this note

- Initial version, written alongside the plan, before implementation.
- Package renamed to the `thirdparty.unipath` namespace package.
- Implementation done: planned entries confirmed, rows added for `--` handling, authority parsing, normalization and JSON line separators, and a Verified section.
