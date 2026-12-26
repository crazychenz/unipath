# PLAN: pure-Python `unipath` library and CLI

Status: implemented (see "Implementation notes" at the end for where the result differs from this plan). Grammar reference: [../../README.md](../../README.md) (cited below as README §n). Behavior reference for `resolve`: the Go tool in [../../golang/](../../golang/README.md) (usage: [../../golang/docs/unipath.md](../../golang/docs/unipath.md), its own plan: [../../golang/docs/plans/PLAN-unipath.md](../../golang/docs/plans/PLAN-unipath.md)). Differences between the two implementations are tracked in [../notes/golang-v-python.md](../notes/golang-v-python.md).

## 1. Goals

One installable package, `unipath`, that does four things:

1. **Generate** unipaths programmatically: build elements and chains from Python code, with the grammar's encoding and ordering rules applied for you.
2. **Serialize and parse** unipaths: canonical form, brief form, a JSON array of element strings, and a single `#`-joined string. Parsing accepts all of them and gives back the same model.
3. **Resolve** a local path into a unipath, with the same output as the Go tool for the same system (README §1 to §8, Go plan §6).
4. **Provide a CLI**, `unipath`, with a working `resolve` subcommand and an `index` subcommand that is a stub.

Design constraints, all from the request:

- Pure Python. No C extensions, no cgo-style helpers, no subprocesses to `lsblk`/`blkid` (the Go tool does not run helper programs either).
- Standard library only at run time. The only external code anywhere is the build backend named in `pyproject.toml` and optional developer tools (§11).
- Python 3.9 and later. No syntax or library feature newer than 3.9 (§10).
- Human-readable code: small modules, plain functions and frozen dataclasses, type hints, short docstrings that cite the README section they implement, no metaprogramming.
- Installable with `pip install .` (and from a wheel) through `pyproject.toml` alone, no `setup.py`.

### Out of scope here

Each of these gets its own plan later. Section 8 says how the design leaves room for them.

- **Indexing media** (archives, disc images, compressed streams, cloud buckets) and every driver it would produce (`ns+zip`, `dat+gzip`, `ns+tar`, `dev+qcow2`, ...).
- **Entity UUIDs** (README §4): the UUIDv5 namespace constant is not frozen in the README yet, and UUIDs belong to the index.
- **Anchored path resolution, comparison** (README §6), and the index itself. An anchor element can be built, rendered and parsed, nothing more.
- **macOS and BSD probing.** They get a stub that reports "unsupported platform", as in Go.
- **Secrets.** As in README §5, nothing here reads credentials. Network mounts yield `cred.user` only when the mount table names a user, never a password.

## 2. Decisions needed before coding

Each has a default I will use unless told otherwise.

1. **Where the code lives.** A `python/` folder next to `golang/`, so the repository can hold several implementations (the same rule the Go plan set). Plan and notes stay in the repository-level `docs/`, as requested. The folder is a self-contained project: `pyproject.toml`, `src/`, `tests/`, a short `README.md`.
2. **Package name (settled).** The import package is `thirdparty.unipath`, which avoids the clash with the unrelated `Unipath` project on PyPI (and its top-level `unipath` import). `thirdparty` is a **namespace package** (PEP 420) shared with other projects, so this project must not ship a `thirdparty/__init__.py`; it ships only `thirdparty/unipath/`. Distribution name `thirdparty-unipath`, console script `unipath`. Consequences are in §6.
3. **Build backend.** `setuptools>=61` (reads `[project]` metadata, is available everywhere pip is). It is a build-time requirement only. Runtime `dependencies = []`. The alternative, `flit_core`, is smaller but less familiar.
4. **Source layout.** `src/thirdparty/unipath/` (no `__init__.py` in `thirdparty/`), rather than a top-level package, so tests always run against the installed package and not against the working directory.
5. **Test runner.** `unittest` (stdlib), so the test suite needs nothing installed. Tests stay pytest-compatible (plain `TestCase` classes) for people who prefer it.
6. **Version.** One place: `src/thirdparty/unipath/_version.py` containing `__version__ = "0.1.0"`, read by setuptools (`dynamic = ["version"]`, `attr`). The CLI prints it with `--version`. Go's `+<sha>`/`.dirty` suffix for development builds is not reproduced (see the notes file).
7. **Behavior parity target.** "Same behavior" means: for the same system and the same arguments, the Python CLI prints the same canonical string, the same brief string, the same `--lines` output, the same JSON structure, and exits with the same status. It does not mean identical help text, error wording, or diagnostic wording. A differential test (§9) checks the first group against the Go binary. Every unavoidable deviation is recorded in the notes file.
8. **Exit code for the `index` stub.** `1` (not implemented is a failure, and `0` would let scripts believe an index was built). The message goes to stderr.
9. **Native scheme codecs in v1.** Only `smb` and `nfs`, because those are what `resolve` emits. `s3`, `https`, `ftp`, `file` are registered (so they parse and render with correct types) but have no codec yet. Their elements round-trip verbatim and skip codec-specific normalization. Writing the full codecs belongs with the index work.

## 3. Package layout

```
python/
  pyproject.toml
  README.md                     install, quick start, link to the grammar
  src/thirdparty/              namespace package: NO __init__.py here
    unipath/                   (every module below lives in this folder)
    __init__.py                 the small public API (§4.6); nothing else is public
    __main__.py                 python -m thirdparty.unipath
    _version.py
    encode.py                   percent-encoding sets, encode/decode, '~' key escaping
    model.py                    Element, Filter, Chain, Form (frozen dataclasses)
    build.py                    friendly constructors: dev(), ns(), dat(), native(), anchor()
    render.py                   canonical and brief rendering, chain joining
    parse.py                    string / JSON array  ->  model; normalization
    registry.py                 driver table, fs-name maps, timestamp encodings, Rules
    validate.py                 optional chain validation against README §2
    hashing.py                  streaming multi-algorithm hasher, is.hash formatting
    partition/
      gpt.py                    GPT header and entries
      mbr.py                    MBR sector
    resolve/
      __init__.py               resolve_path(): picks the platform prober
      common.py                 Options, Result, Diag, Facts, finish() (file facts + dat element)
      linux.py                  mountinfo, sysfs, udev, device stack
      windows.py                mapping logic (pure) + ctypes calls kept in windows_api.py
      windows_api.py            ctypes only; imported lazily on Windows
      stub.py                   every other platform
    index/
      __init__.py               reserved: raises NotImplementedError (§8)
    cli/
      __init__.py               main(argv) -> int
      commands.py               subcommand table, top-level usage
      resolve_cmd.py            flags, output modes, exit status
      index_cmd.py              the stub
  tests/
    fixtures.py                 generators for GPT/MBR images and fake /proc and /sys trees
    test_encode.py  test_render.py  test_parse.py  test_build.py  test_validate.py
    test_hashing.py  test_gpt.py  test_mbr.py
    test_linux_mountinfo.py  test_linux_stack.py  test_windows_logic.py
    test_resolve_files.py  test_cli.py
    test_go_parity.py           optional differential test against the Go binary
```

The split mirrors the Go packages (`encode`, `grammar`, `registry`, `hash`, `gpt`, `mbr`, `probe`, `probe/linux`, `probe/windows`) so a reader can open the two implementations side by side. The pieces Go does not have are `parse`, `build`, `validate` and `index`.

## 4. Library design

### 4.1 Model (`model.py`)

Plain, immutable, hashable values. Immutability keeps chains safe to share and makes tests simple. Everything is a frozen `dataclass` with tuples instead of lists.

```python
class ElementType(str, Enum):      # str mixin keeps rendering trivial
    DEV = "dev"; DAT = "dat"; NS = "ns"

@dataclass(frozen=True)
class Param:                       # one query key
    key: str
    value: Optional[str] = None    # None: bare native key, renders without '='

@dataclass(frozen=True)
class Element:
    type: ElementType
    driver: str = ""               # "" for the bare dat: pass-through
    native: bool = False           # native scheme: written under its own name, no "type+"
    authority: str = ""
    name: str = ""                 # decoded path after the first '/'; see below
    native_keys: Tuple[Param, ...] = ()   # locator keys, original order, never reordered
    filters: Tuple[Filter, ...] = ()      # id./is./hint./cred. keys

@dataclass(frozen=True)
class Filter:
    key: str                       # always starts with a reserved prefix
    value: str
    source: str = ""               # provenance for JSON output; never rendered

@dataclass(frozen=True)
class Anchor:                      # unipath://<uuid>.<host>[/path], README §3
    uuid: str; host: str; name: str = ""

Chain = Tuple[Union[Element, Anchor], ...]   # wrapped in a small class, see below
```

Decisions inside the model:

- **`name` holds the decoded name after the first `/`**, exactly as Go's `Element.Name` does: `ns+tar:/etc/passwd` has name `etc/passwd`, `ns+tar://etc/passwd` has name `/etc/passwd`. Rendering always writes the delimiter, so the name never carries it.
- **Names are `str` with surrogate escapes** for bytes that are not valid UTF-8 (the same convention `os.fsdecode` uses). Encoding goes through `os.fsencode`-style `str.encode("utf-8", "surrogateescape")`, so a Linux path with arbitrary bytes round-trips exactly, as Go's byte strings do. See the notes file.
- **`Chain` is a thin class** over a tuple of elements with `render(form)`, `__str__` (canonical), `to_json_list(form)`, `append`/`+` (returning a new chain), `validate()`, and `__iter__`/`__len__`/`__getitem__`. It is not a list subclass, so nothing can mutate it by accident.
- **Filters are validated at construction**: the key must begin with `id.`, `is.`, `hint.` or `cred.` (the closed set, README §5). A native key that begins with a reserved prefix or `~` is legal in `native_keys`; rendering escapes it.
- **Provenance (`source`) is excluded from equality and hashing** (`field(compare=False)`), so two elements that differ only in where a fact came from are equal. It exists for `--json`.
- `Form` is an enum with `CANONICAL` and `BRIEF`.

### 4.2 Generating unipaths (`build.py`)

The model constructors are explicit but verbose, so `build.py` offers short helpers. Keyword arguments become filters by prefix, with `_` after the prefix mapped to `.`. This is the only bit of cleverness and it is a ten-line function.

```python
from thirdparty.unipath import dev, ns, dat, native, anchor, Chain

chain = Chain.of(
    dev("nvme", hint_model="Samsung SSD 980", hint_serial="S64DNX0T123456"),
    dev("gpt", id_guid="5e2a9a6c-1f08-4b7d-8c41-0d52aa77f19b", id_index=2),
    ns("ext4", "/home/me/a.zip", is_inode=1310725, is_mtime=1764323998),
    ns("zip", "/docs/b.txt", id_occurrence="last"),
    dat(is_hash={"sha256": "ab12..."}, is_size=9120),
)
print(chain)                    # canonical
print(chain.render(Form.BRIEF))
```

Rules:

- `dev(driver, **filters)`: the path is always `/` (README §3, device elements).
- `ns(driver, path="/", **filters)` and `native(scheme, authority, path="/", keys=(), **filters)`.
- `dat(driver=None, **filters)`: bare `dat:` or `dat+gzip:/`.
- `anchor(uuid, host, path="")`.
- Filter keyword names are `<prefix>_<rest>` where the prefix is `id`, `is`, `hint` or `cred`. Anything else raises `ValueError` naming the key. The unnamed escape hatch is `Element(..., filters=(Filter("id.x", "1"),))`, which also allows keys whose remainder contains `_` or `.`, such as `hint.volume_id` (written `hint_volume_id`, because only the first `_` is the prefix separator).
- Values are converted with `str()`, except that `is_hash` accepts a mapping `{algorithm: hex}` or a full list of `HashEntry(algo, length, offset, value)` and is formatted by `hashing.format_hash` (README §5: four fields, entries sorted, each (algorithm, length, offset) once).
- `path` accepts the native name with or without a leading `/`; the first `/` is treated as the delimiter only when the argument starts with `/`, so `ns("tar", "//etc/passwd")` gives name `/etc/passwd` and `ns("tar", "etc/passwd")` gives name `etc/passwd`. This follows README §3 and is covered by tests.

### 4.3 Serialization (`render.py`, `encode.py`)

A direct port of the Go renderer (`grammar.Render`, `encode.Encode`), which already implements README §3 and §4:

- Percent-encoding with three allowed-character sets (path, query, authority); unreserved characters are never encoded; hex digits upper case; `#` and `'` always encoded; encoding works on the UTF-8 bytes of the string.
- Scheme: native → its own name; bare `dat` → `dat`; brief and the driver has a single output type → driver only; otherwise `type+driver`.
- Path: `//authority` when there is one; the `/` delimiter is written when there is a name, an authority, or in canonical form (brief form omits an empty path, as `dvdrom:?...`).
- Query: native keys first in original order, each key escaped with the extra `~` when needed; then annotation keys sorted by key and then value (compared as UTF-8 bytes, as Go compares strings); brief form drops filters equal to the registry default and shortens `is.hash` entries with default length and offset and a colon-free digest to `algo:value`.
- Chain: elements joined by `#`.

Additional output forms the library offers (Go only prints strings and its own JSON):

- `chain.to_json_list(form)`: the JSON-array-of-element-strings representation from README §3, returned as a `list[str]`; `dumps_json_list` writes it.
- `chain.to_dict()` and `thirdparty.unipath.cli` JSON: the detailed structure that `resolve --json` prints (§5.6).

### 4.4 Parsing (`parse.py`)

Go does not parse arbitrary unipaths; Python adds it. It is the inverse of rendering, so `parse_chain(chain.render(f)) == chain` is the central property test, for both forms.

Entry points:

- `parse_chain(text)`: a `#`-joined string.
- `parse_elements(strings)`: a sequence of element strings (the shell-argument and JSON-array representations).
- `parse_json(text)`: a JSON array of element strings.
- `parse_element(text)`: one element.

Algorithm for one element, following README §3 literally:

1. An element starting with `unipath://` is an anchor: `<uuid>.<host>[/path]`, UUID lowercase and hyphenated, host a DNS name. Otherwise:
2. Split `scheme ":" rest`. The scheme is split at `+` only when the part before it is `dev`, `dat` or `ns`, so `git+ssh` stays whole.
3. If `rest` starts with `//`, the authority runs to the next `/`, `?` or end. The path starts at the first `/` after it. For an element without an authority, the first `/` of `rest` is the delimiter and the remaining text is the name verbatim (so `//etc/passwd` gives name `/etc/passwd`). An element in brief form may have no `/` at all (`dvdrom:?id.session=1`), meaning an empty name.
4. Split the query at the first `?`, then on `&`. A key starting with `~` has exactly one `~` removed and is native. Otherwise a key with a reserved prefix is an annotation; any other key is native. Query values are percent-decoded; a malformed escape raises `ParseError` with the offset.
5. Percent-decoding yields bytes, which become the `str` name (UTF-8 with surrogate escapes).
6. **Type resolution in brief form.** `type+` may be absent when the driver has a single output type, so the type comes from the registry. A driver name that is unknown, or registered under more than one type, raises `ParseError` unless written as `type+driver`. A scheme that is unknown to the registry and written without `type+` is rejected in strict mode (the default) and kept as an opaque native element with a warning in lenient mode (`parse_chain(text, strict=False)`), so a newer producer's output can still be read and re-rendered.
7. Brief `is.hash` entries (`algo:value`) are expanded to the four-field canonical form, and defaulted filters dropped in brief form are not re-added: parsing does not invent facts. Re-adding defaults is the job of an explicit `chain.canonicalize()` that uses the registry.

Normalization (`normalize=True` by default, README §3, "Normalization"): decode percent-escapes of unreserved characters and upper-case hex digits, nothing else. No dot-segment or empty-segment collapsing. A native scheme's codec (`smb`, `nfs` in v1) may add locator normalization such as lower-casing a DNS host. The model stores decoded values, so rendering reproduces the normal form automatically; normalization therefore only matters for comparing raw strings, and `parse_chain(x).render()` is the library's normalizer.

Errors: `ParseError(ValueError)` carries the element index and character offset, and its message quotes the element. Parsing never touches the filesystem or the registry's index data.

### 4.5 Validation (`validate.py`)

README §2 and §7 describe validation by registry, which Go does not implement (it only produces chains it built itself). Python offers it as an explicit call, `chain.validate() -> list[Problem]`, never run implicitly, because `resolve` must be able to print partial chains. Checks:

- every transition is in the README §2 table (input type to output type), using each driver's declared input and output types;
- a root device or root remote namespace appears only first, and an anchor only first;
- an `ns` element in the middle has a non-root path (it must select data for the next element); only the last element may end at a directory or a namespace root;
- device elements have the path `/`;
- filter keys are known to the driver, otherwise an informational note (unknown keys are legal, README §5).

`Problem` is a small dataclass (`index`, `severity`, `message`). A strict helper, `chain.require_valid()`, raises on the first error.

### 4.6 Public API (`__init__.py`)

Exported and documented: `Element`, `Anchor`, `Filter`, `Param`, `Chain`, `ElementType`, `Form`, `dev`, `ns`, `dat`, `native`, `anchor`, `parse_chain`, `parse_elements`, `parse_json`, `parse_element`, `ParseError`, `resolve_path`, `ResolveOptions`, `ResolveResult`, `__version__`. Everything else is internal (modules not starting with `_` may be imported, but only the names above are covered by compatibility promises).

### 4.7 Registry (`registry.py`)

A port of `internal/registry`, kept as plain data:

- A `Driver` dataclass: `type`, `name`, `time_encoding`, `defaults` (static), `families` (alternate-key families, first key is the primary key).
- The same driver set as Go: root `dev` drivers (`nvme`, `sata`, `scsi`, `usb`, `virtio`, `mmc`, `dvdrom`, `disk`, `loop`), `gpt` (family guid, index), `mbr` (index), `luks` (uuid), `lvm` (uuid, name), `md` (uuid), the `ns` file systems, `ntfs` with FILETIME, and the native `smb` and `nfs`.
- The Linux and Windows file-system-name maps, with the same `sanitize` rule for unknown names (lower case ASCII letters, digits, `-` and `.` kept, everything else `-`, empty becomes `unknown`).
- `Rules`, the object the renderer asks about single-output drivers and filter defaults.
- Each driver also records `input_types` and `output_types`, which `validate.py` uses. Go's registry does not carry them yet; they come straight from README §2.

Extensibility: `register_driver(driver)` adds an entry at run time, and the registry also loads drivers from the `thirdparty.unipath.drivers` entry-point group (`importlib.metadata`, standard library; on 3.9 `entry_points()` returns a dict, handled in one small helper). Future index plug-ins use this to add `zip`, `tar`, `gzip` and friends without touching this package (§8).

## 5. `resolve`: behavior to reproduce

This section is the contract. It restates the Go behavior (read from the Go source) in the order the Python code will follow. Anything marked **(Go quirk)** is reproduced on purpose.

### 5.1 Pipeline (`resolve/common.py`, `resolve/linux.py`)

1. **Real path.** Make the argument absolute and resolve symlinks. With `--no-follow` resolve only the directory part, keep the final component, and `lstat` it. A missing path is an error (exit 1), not a partial result.
2. **Facts.** `Facts(regular, dir, size, mtime, inode)` from `os.stat` (or `os.lstat`). Kind is `file`, `dir` or `other`.
3. **Mount.** Parse `/proc/self/mountinfo`; pick the mount whose mount point is the longest path-component prefix of the real path, and among equal ones the last in the table (topmost when stacked). `unescape` handles `\040` and friends. Malformed lines are skipped.
4. **Namespace path.** The mount's root (non-empty for bind mounts and btrfs subvolumes) joined with the part of the real path below the mount point, no leading slash.
5. **Network mounts** become native elements: `cifs`/`smb3` to `smb://host/share/path` (with `cred.user` from the `username=` or `user=` superblock option, never a password); `nfs`/`nfs4` to `nfs://host/export/path`. Backslashes in the source are treated as `/`. A source that does not parse falls through to the block-device path.
6. **Device stack** (§5.2), then the `ns` element named by the registry mapping of the file-system type. An unknown type is kept as its sanitized name with a warning.
7. **File facts** (`finish()`): `is.inode` and `is.mtime` on the `ns` element, then for a regular file a trailing bare `dat:` element carrying `is.hash` and `is.size`.
8. Partial results: a chain that does not start at a root is marked partial (tmpfs, proc, overlay, FUSE without a device, unknown device-mapper targets, multi-device volumes). It is still printed.

### 5.2 Linux device stack (`resolve/linux.py`)

Works from `major:minor` through `/sys/dev/block/MAJ:MIN` exactly as `stack.go` does:

- btrfs and FUSE block devices report major 0; the mount source (`/dev/...`) is then stat-ed for its device number. `fuseblk` takes its real type from udev `ID_FS_TYPE`.
- A node with a `partition` file is a partition. Recurse into the parent disk first, then build the partition element (below).
- A whole disk is classified by name and sysfs path, in this order: `nvme*`, `sr*` (`dvdrom`), `mmcblk*`, `vd*`, USB path, `/virtio` path, `ataN` path (`sata`), `sd*` (`scsi`), else `disk` with a warning. The USB, ATA and virtio tests are regular expressions over the sysfs path.
- Root disk element: `hint.model` from `device/model` then udev `ID_MODEL` (underscores to spaces); `hint.serial` from `device/serial`, then `serial`, then udev `ID_SERIAL_SHORT`. `dvdrom` carries only `hint.volume_id` from udev `ID_FS_LABEL`. Hints are emitted only when non-empty, never synthesized.
- Partition element: scheme and GUID from udev (`ID_PART_ENTRY_SCHEME`, `ID_PART_ENTRY_UUID`, `ID_PART_TABLE_UUID`) when present, otherwise read the partition table directly from `/dev/<disk>` (`partition/gpt.py`, `partition/mbr.py`). `dev+gpt` gets `id.guid` (if known) and `id.index`; `dev+mbr` gets `id.index` and `hint.signature` (8 hex digits). If the disk cannot be read, `id.guid` is omitted with a warning and the element keeps `id.index`.
- Layers: `loop*` follows `loop/backing_file` by resolving that file recursively (hashing off, trailing `dat` dropped, depth capped at 8, `(deleted)` backing files rejected); `dm-*` reads `dm/uuid` and `dm/name` (`CRYPT-LUKS*` gives `dev+luks` with `id.uuid` hyphenated 8-4-4-4-12; `LVM-*` gives `dev+lvm` with `id.uuid` formatted 6-4-4-4-4-4-6 and `id.name` as `vg/lv` with `--` undoubled); `md*` reads `slaves/` and udev `MD_UUID`. More than one slave makes the chain partial and follows the first. `nbd`, `zram`, `ram` are not nameable (partial). Stack depth is capped at 16.
- Sector size from `queue/logical_block_size` (at least 512). `size` and `start` files are in 512-byte units and are converted. GPT parsing prefers the entry whose first LBA matches the partition start, then the entry index.

### 5.3 Windows (`resolve/windows.py`, `resolve/windows_api.py`)

Same split as Go: pure mapping logic that tests run on any OS, and a thin API layer that only runs on Windows. The Python API layer uses `ctypes` (`ctypes.windll.kernel32`) in place of `golang.org/x/sys/windows`:

- Open a query handle (`CreateFileW`, no data access, `FILE_FLAG_BACKUP_SEMANTICS`, plus `FILE_FLAG_OPEN_REPARSE_POINT` for `--no-follow`), `GetFileInformationByHandle`, `GetFinalPathNameByHandleW`, `GetVolumePathNameW`, `GetDriveTypeW`, `GetVolumeInformationW`.
- `IOCTL_VOLUME_GET_VOLUME_DISK_EXTENTS`, `IOCTL_STORAGE_QUERY_PROPERTY`, `IOCTL_DISK_GET_DRIVE_LAYOUT_EX` through `DeviceIoControl`, with the response buffers decoded using `struct` and explicit little-endian formats, never by overlaying `ctypes.Structure` on kernel layouts.
- Mapping logic, ported function for function: `strip_prefix`, `parse_unc`, `ns_path` (drop the drive letter, `\` to `/`, keep `name:stream`), `bus_driver`, `build`. UNC and mapped network drives become `smb://host/share/rest`. NTFS `is.mtime` is the FILETIME integer.
- On Windows the file index is read from the open handle and reported as `is.inode` (the Go prober does too). `os.stat().st_ino` is not used on Windows, so both tools report the same value.
- Like the Go version, this prober is written against the Win32 documentation and verified on Linux only through its logic tests. That limit is stated in the README and the usage docs.

### 5.4 File facts and hashing (`hashing.py`, `resolve/common.py`)

- Algorithms: `md5`, `sha1`, `sha256`, `sha512`, `crc32` (default `sha256`). `hashlib` for the first four (constructed with `usedforsecurity=False`, available from 3.9, so FIPS builds do not refuse md5), `zlib.crc32` for the last, formatted as 8 lower-case hex digits to match Go's `crc32.NewIEEE` plus `hex`.
- One pass over the file for all chosen algorithms, with a 1 MiB buffer (`readinto` into a reusable `bytearray`).
- Open the file once; `fstat` the open handle before and after; hash only if the file stayed a regular file and the bytes read equal the size before and after and the modification time did not change; otherwise warn and omit the hash and keep `is.size` from the earlier stat.
- `--no-hash`, and `--max-bytes N` (0 means no limit), skip hashing with an informational diagnostic and keep `is.size`.
- `is.hash` canonical form `algo:length:offset:value,...` with empty length and offset for a whole stream, entries sorted by algorithm.
- `is.mtime`: encoded by the namespace driver's time encoding: Unix seconds (the whole seconds of the modification time, floored; taken from `st_mtime_ns // 1_000_000_000` so no float is involved) or FILETIME ticks (`(seconds + 11644473600) * 10**7 + nanoseconds // 100`).
- A directory or other kind gets `is.inode` and `is.mtime` but no `dat` element; "other" adds an info diagnostic.

### 5.5 Diagnostics

`Diag(level, msg)` with level `"info"` or `"warn"`; `Result.warn()` and `Result.info()` helpers. In text mode, warnings go to stderr as `unipath: <path>: warn: <msg>` (info lines only with `--verbose`), and a partial result adds `unipath: <path>: partial: the chain below does not start at a root`. In JSON mode they are in the `diagnostics` array. Wording of individual messages follows Go where practical and is not part of the contract.

### 5.6 CLI behavior (`cli/`)

`unipath <command> [flags] [args]`, `unipath help [command]`, `unipath --version`/`-V`, `unipath --help`/`-h`; the top-level usage lists the commands sorted by name. Implemented with `argparse` (standard library), configured so it behaves like the Go tool's GNU-style flags:

| Concern | How |
|---|---|
| Flags after paths, combined short flags (`-bl`), `--hash=md5` and `--hash md5` | `argparse` already does this |
| `--` ends flag parsing | `argparse` already does this |
| Abbreviated long options (`--br` for `--brief`) | `allow_abbrev=False`, since pflag does not abbreviate |
| Exit status for a usage error | argparse exits with 2, which would collide with "partial". A small `ArgumentParser` subclass overrides `error()` to print `unipath resolve: <message>` and the "Run ... --help" hint to stderr and return 1 |
| `--help` output | goes to stdout, exit 0 (Go does the same); no paths given prints usage to stderr, exit 1 |
| Hidden flag | `--sysroot` (tests only), `help=argparse.SUPPRESS` |

`resolve` flags are identical to Go's:

| Flag | Meaning |
|---|---|
| `-b`, `--brief` | brief form |
| `-j`, `--json` | JSON array, one result per path |
| `-l`, `--lines` | one element per line |
| `--hash a,b` | algorithms (default `sha256`); an unknown name or an empty list (without `--no-hash`) is a usage error |
| `-n`, `--no-hash` | skip hashing |
| `--max-bytes N` | skip hashing larger files |
| `-P`, `--no-follow` | name a final symlink itself |
| `-s`, `--strict` | any warning is an error (exit 1) |
| `-v`, `--verbose` | also print info diagnostics |

Output and exit status, per path in order: a hard error (unreadable or missing path, unreadable mountinfo) prints `unipath: <path>: <error>` to stderr (or is recorded as `{"input": ..., "error": ...}` in JSON) and raises the status to 1; a partial chain raises the status to 2 unless the status is already 1; a warning under `--strict` raises it to 1. The final status is 0, 1 or 2 with "1 outranks 2". Text mode prints one canonical or brief string per path, or one element per line with `--lines`.

JSON result, field for field the same as Go's (`input`, `real_path`, `kind`, `complete`, `canonical`, `brief`, `elements[]` with `scheme`, `canonical`, `brief`, `filters[]` of `key`, `value`, `source`, `diagnostics[]` of `level`, `msg`, `error`), with Go's `omitempty` rules (empty strings, empty lists and false-ness of the omitted fields are left out; `complete` is always written). Written with two-space indent, `ensure_ascii=False`, and a trailing newline; no paths means `[]`.

`index` subcommand (`cli/index_cmd.py`): accepts and ignores any arguments, prints `unipath index: not implemented yet` to stderr, exit 1. `unipath help index` and `unipath index --help` print a short description that says the same. It appears in the command list with the summary "index media and produce unipath references (not implemented yet)".

## 6. Packaging (`pyproject.toml`)

```toml
[build-system]
requires = ["setuptools>=61"]
build-backend = "setuptools.build_meta"

[project]
name = "thirdparty-unipath"   # decision 2
dynamic = ["version"]
description = "Universal path grammar: build, parse and resolve unipaths"
readme = "README.md"
requires-python = ">=3.9"
dependencies = []              # standard library only
license = { text = "<same licence as the repository>" }
classifiers = [ ... "Programming Language :: Python :: 3.9" through 3.14,
                "Operating System :: POSIX :: Linux", "Operating System :: Microsoft :: Windows",
                "Typing :: Typed" ]

[project.scripts]
unipath = "thirdparty.unipath.cli:main"

[project.optional-dependencies]
dev = ["ruff", "mypy"]         # optional; tests need none of these

[tool.setuptools.dynamic]
version = { attr = "thirdparty.unipath._version.__version__" }

[tool.setuptools.packages.find]
where = ["src"]
namespaces = true             # keep thirdparty/ a namespace package (no __init__.py)

[tool.setuptools.package-data]
"thirdparty.unipath" = ["py.typed"]

[tool.ruff]
target-version = "py39"
```

Notes:

- `main` returns an `int` and the console script wrapper calls `sys.exit(main())`, so exit statuses survive.
- The licence text is the repository's (the Go side has none declared in what I read; check before the first release).
- `py.typed` ships so type checkers use the hints.
- A wheel is pure Python and platform independent (`py3-none-any`).
- Release process (tag prefix such as `py-v0.1.0`, a GitHub workflow) is deliberately not planned here. The Go notes warn that the `v*` tag trigger is repository-wide; the Python release should use its own prefix when it is planned.

## 7. Module-by-module notes (readability rules)

- One responsibility per module; modules stay under about 300 lines. `resolve/linux.py` is the largest and will be split into `mountinfo.py`, `sysfs.py` and `stack.py` (as Go does) if it grows past that.
- Functions take plain arguments and return plain values. The only classes are the dataclasses of the model, `Options`/`Result`/`Facts`, `Env`, and the tiny `ArgumentParser` subclass.
- The Linux prober reads the system only through an `Env` object (a root directory, `open_disk`, `dev_number`), the same trick as Go's `Env`, so tests point it at a generated tree in a temporary directory. `--sysroot` is the hidden flag that does the same for the CLI.
- Every module docstring names the README sections it implements.
- No clever iteration tricks: explicit loops where Go has explicit loops, so the two stay easy to compare.
- `from __future__ import annotations` at the top of each module that uses type hints, so `Optional[X]` and `list[str]` style hints in annotations are not evaluated on 3.9 (but see §10: annotations only, never at run time).
- Docstrings in plain sentences; comments explain why, not what.

## 8. Room for indexing media (not implemented here)

The goal of this section is that the later plan only adds code. It adds nothing to the model.

- **The model already has what indexers produce.** Anything an indexer finds inside a zip, tar, ISO, qcow2 image or S3 bucket is an `Element` with a type, a driver, a name and filters; `Chain.append`/`+` extends a resolved chain. `ns+zip:/b.txt?id.occurrence=last`, `dat+gzip:/`, `dev+qcow2:/` need only registry entries.
- **Registry plug-ins.** `register_driver()` and the `thirdparty.unipath.drivers` entry-point group (§4.7) let a separate distribution (or a later `thirdparty.unipath.index` module) add drivers with their input and output types, defaults, families, hash scope and, for native schemes, a codec. `validate()` and brief-form parsing pick them up automatically.
- **A narrow interface for sources.** `thirdparty/unipath/index/__init__.py` is reserved and defines nothing public in v1 but one comment-documented sketch of the intended shape: an `Indexer` takes a resolved `Chain` (the container so far) and yields child entries as `(Element, Facts)` pairs, where `Facts` is the same dataclass `resolve` already uses (size, mtime, hash). Importing `thirdparty.unipath.index` raises `NotImplementedError` with the same message as the CLI stub, so nothing can silently depend on it.
- **Handlers are discovered by driver name** through a second entry-point group, `thirdparty.unipath.indexers`, again read with `importlib.metadata`. The group is documented in the README as reserved, not read in v1.
- **Streaming.** Indexers will need the same hashing helper over arbitrary streams (a decompressed member, an S3 object). `hashing.compute(stream, algorithms)` already takes any binary file object, not a path, for this reason.
- **Entity identity.** `Element` exposes `identity_fields()`, returning exactly what README §4 says goes into the identity string (driver, normalized locator, selecting `id.` filters, the family's primary key only), but UUID derivation is not written (the constant is not frozen). This keeps the later UUID code a pure function of the model.
- **CLI.** `index` is in the command table already; replacing the stub is a one-file change.
- **Not decided here:** index storage, anchor resolution, comparison outcomes (README §6), and how `resolve` would look inside archives. The Go plan lists the same exclusions.

## 9. Testing

Rules carried over from the project: tests generate their own inputs; no committed disk images, no captured golden files; fixtures are deterministic writers in `tests/fixtures.py`.

- **Encoding and rendering** (`test_encode`, `test_render`): table tests for the README §3 and §4 examples (every example in README §8 becomes a test: build with the API, assert the canonical string, assert the brief string); `'` and `#` in names, a native key that starts with `id.` or `~`, the `//etc/passwd` double-slash rule, an empty path written `/` or omitted in brief form, a sorted-annotation case, non-UTF-8 bytes in a name.
- **Parsing** (`test_parse`): round trip of every example in both forms; property-style test over a deterministic pseudo-random chain generator (`random.Random(seed)`, no external library) asserting `parse(render(c)) == c`; error cases (bad escape, unknown brief driver, ambiguous driver, bad anchor UUID); `git+ssh` stays whole; JSON array input; normalization of lower-case hex and encoded unreserved characters.
- **Validation** (`test_validate`): each README §2 transition valid and invalid; misplaced roots and anchors; mid-chain root path.
- **Hashing** (`test_hashing`): generated files with digests computed independently (and cross-checked against fixed known vectors such as the empty file), a zero-byte file, a file larger than the buffer, a file that shrinks during the read (the file object is a test double), `is.hash` four-field formatting and ordering.
- **Partition tables** (`test_gpt`, `test_mbr`): fixture writers produce GPT (primary, backup, bad header CRC, bad entry CRC) and MBR images in memory using `struct`; parsers read from `io.BytesIO`.
- **Linux prober** (`test_linux_*`): fixtures write fake `/proc/self/mountinfo`, `/sys/dev/block/...` symlinks, sysfs attribute files and `/run/udev/data` entries into a temporary directory, for these stacks: whole-disk file system, partition, LUKS over partition, LVM over LUKS, loop over a file on a partition (recursion), a loop cycle (depth cap), md with two slaves (partial), btrfs subvolume (major 0 plus mount root), NFS and CIFS mounts, tmpfs (partial), udev missing (partition table read from the image), unreadable disk (`id.guid` omitted).
- **Windows logic** (`test_windows_logic`): `parse_unc`, `ns_path` (case-insensitive mount prefix, drive-letter fallback, `name:stream`), `bus_driver`, and `build` with fake `VolumeInfo` for disk, optical, UNC, multi-extent and RAW cases. The ctypes layer is not imported off Windows.
- **CLI** (`test_cli`): `main(argv)` with a fake prober injected (the same seam Go uses): text, `--brief`, `--lines`, `--json` field by field, exit statuses 0, 1 and 2 and the precedence rule, `--strict`, `--verbose`, usage errors returning 1 (the argparse override), `--` before a dash-leading path, `-bl` combined, `index` stub message and status, `--version`, `help resolve`.
- **End-to-end on the real system** (`test_resolve_files`): creates a temporary file, resolves it with the real Linux prober, and checks the structure (the last two elements are `ns+...` and `dat:` with the correct `is.size` and `is.hash`; the hash matches `hashlib`). Skipped on non-Linux hosts and when the host mount cannot be classified (for example a container with an overlay root, which is partial by design).
- **Differential test against the Go binary** (`test_go_parity`, opt-in with `UNIPATH_GO_BIN=/path/to/unipath`; the repository has a prebuilt one in `golang/dist/`): both tools run with `--sysroot` over the same generated fake tree and the same temporary target files, and the test compares canonical, brief, `--lines` and JSON output and exit status. The fake tree declares the temporary directory as a mount point so the real file can be stat-ed and hashed while the device stack comes from the fixtures. Wording of diagnostics is excluded from the comparison. This is the main guard for "same behavior".
- **Python version coverage:** `tox` is not used (external). The CI plan is a matrix of the oldest (3.9) and newest supported interpreters running `python -m unittest discover`; the exact CI file is outside this plan.
- **Optional integration test** (root, loop device, `mkfs.ext4`, mount), gated by `UNIPATH_INTEGRATION=1`, same as Go's, ported later if useful. Test code may call those tools; the library never does.

## 10. Python 3.9 compatibility rules

Checked with `ruff check --target-version py39`, with `python3.9` when one is available, and by the CI matrix:

- No `match` statements, no `X | Y` unions or `list[str]` hints evaluated at run time (annotations are fine under `from __future__ import annotations`; `typing.Optional`, `Union`, `Tuple` are used where a hint must be evaluated, such as `dataclass` field types that are introspected).
- No `dataclass(slots=True)`, `kw_only=True`, `zip(strict=True)`, `int.bit_count`, `os.path.realpath(strict=True)` (3.10), `pathlib.Path.hardlink_to` (3.10), `importlib.metadata.entry_points(group=...)` (3.10; use the dict form on 3.9), `tomllib` (3.11), `ExceptionGroup`, or `typing.Self`/`TypeAlias` (3.10/3.11).
- `str.removeprefix`, `functools.cache`, `os.fsencode` surrogates, `hashlib(usedforsecurity=...)`, `importlib.resources.files` and `zoneinfo` are all 3.9 and allowed.
- Symlink resolution uses `os.path.realpath` (non-strict) followed by an explicit `os.stat`/`os.lstat`, which gives the same missing-path error as Go's `EvalSymlinks` plus `Stat` on every version.
- Argparse differences between versions (3.9 prints "optional arguments:", 3.10 and later "options:") do not matter, because tests do not compare help text.

## 11. Developer tooling

Optional, never required to run or test:

- `ruff` for lint and format (`target-version = "py39"`), `mypy` for the type hints. Both are listed under `[project.optional-dependencies] dev`.
- A short `python/README.md` documents `python -m unittest discover -s tests`, with `PYTHONPATH=src` (or `pip install -e .`).
- No Docker is needed: unlike Go, there is no toolchain to pin. The hidden `--sysroot` flag and the Go parity test are the only places the two builds meet.

## 12. Milestones

0. Project skeleton: `pyproject.toml`, `src/thirdparty/unipath/_version.py`, an empty `cli.main` that returns 0, `python -m unittest` running a placeholder test. Confirm `pip install .` in a clean virtual environment creates a working `unipath` command and a wheel, that `python -m thirdparty.unipath` works, and that the wheel has no `thirdparty/__init__.py`.
1. `encode`, `model`, `render`, `registry` (data only), with tests. Every README §8 example renders to the documented canonical and brief strings.
2. `build` helpers and `Chain` conveniences, with tests; JSON-list output.
3. `parse` and `validate`, with the round-trip property test.
4. `hashing` and `resolve/common.py` (`finish`), file facts with a hard-coded chain.
5. Linux mountinfo, `ns` element, network mounts, partial results.
6. Partition tables (`gpt`, `mbr`) and the Linux device stack: partitions, root drivers, udev enrichment.
7. Layers: loop (recursion), LUKS, LVM, md.
8. CLI: `resolve` flags, text/lines/JSON output, exit statuses, diagnostics, `--strict`; the `index` stub; `help`, `--version`.
9. Differential parity test against the Go binary; fix every divergence or document it in [../notes/golang-v-python.md](../notes/golang-v-python.md).
10. Windows logic and ctypes layer; logic tests on Linux.
11. Packaging polish: classifiers, README, wheel build in a clean environment, 3.9 run, ruff.
12. Usage doc (`python/docs/unipath.md` or a link to the Go one with a deltas section) and cross-links from the top-level README.

Milestones 0 to 5 give a usable library plus the common Linux case (file on a partition). 8 and 9 are the "same behavior as Go" gate.

## 13. Risks and open questions

- **Shared `thirdparty` namespace.** Another distribution that ships `thirdparty/__init__.py` would turn the namespace into a regular package and hide `thirdparty.unipath`. Mitigation: a packaging test that installs the wheel and asserts it contains no `thirdparty/__init__.py`, and imports `thirdparty.unipath` next to another `thirdparty.*` package. Also, `setuptools` needs `namespaces = true` (the default of `find` in `pyproject.toml`, stated explicitly) so the directory is not skipped.
- **Parity drift.** Go and Python can disagree in small ways that tests with fake trees do not reveal (Unicode lower-casing, sorting of non-UTF-8 names, symlink edge cases). The parity test and the notes file are the mitigation; any divergence found becomes either a fix or a documented difference.
- **Windows is unverified on hardware**, like Go's. `ctypes` struct decoding is the riskiest part, so it is done with explicit `struct` formats and tested with captured-by-construction byte buffers.
- **Reading raw disks from Python** needs the same permissions as Go; behavior on `EACCES`/`EPERM` is a warning plus omitted `id.guid`, as in Go.
- **Performance.** Pure Python hashing is as fast as the C code in `hashlib`/`zlib`; the rest is dominated by small file reads. Nothing here needs optimization.
- **Brief-form parsing ambiguity** when two registries disagree about a driver name (for example a plug-in that registers `zip` as both `ns` and `dat`). The parser errors and asks for `type+driver`; it never guesses.
- **Grammar still moving.** README is a working draft. Parsing makes the draft's rules testable for the first time, so I expect the parser to turn up grammar gaps (for example: exactly how a path with no authority and no leading `/` is read in brief form). Those are raised as questions, not decided silently.
- **Index sketch (§8)** is only a sketch. The later plan may change the interface; nothing in v1 depends on it.

## 14. Implementation notes

Where the implementation differs from, or goes beyond, the plan above:

- **Done and verified:** every milestone except real-hardware Windows. 120 tests (`python -m unittest`) pass on Python 3.9 to 3.14; the Go differential test passes on 3.9 and 3.14 over seven fake-system scenarios; a clean `pip install .` gives a working `unipath` command and a wheel with no `thirdparty/__init__.py`. Details: [../notes/golang-v-python.md](../notes/golang-v-python.md), section 10.
- **`--` handling.** `argparse.parse_intermixed_args` treats `--` differently on 3.9 and later versions (the 3.9 run of the tests caught it), so `resolve` splits the arguments at the first `--` itself.
- **Text output is not written through `sys.stdout.buffer`** (§notes plan row): the canonical and brief forms are pure ASCII because every other byte is percent-encoded, so nothing can fail. Only `--json` output switches stdout to UTF-8 with replacement.
- **Authority only for native schemes.** The plan did not say how `//` after the colon is read. The parser treats it as an authority only for native schemes; for every other element it is the delimiter plus a name starting with `/` (README §3's `ns+tar://etc/passwd`).
- **`validate()` has no filter-key check.** No driver declares its known filter keys yet, so there is nothing to check against (the plan's "known to the driver, otherwise an informational note").
- **`index` import message.** `import thirdparty.unipath.index` raises `NotImplementedError("unipath index: not implemented yet")`, as planned; the CLI stub prints the same text.
- **Extras beyond the plan:** `Chain.canonicalize()` (writes registry defaults, which are empty today), `Element.with_filter()`, `Element.identity_fields()`, `registry.Driver.primary_key()`, and a packaging test that checks the namespace layout and the entry-point and `register_driver` paths.
- **`pyproject.toml` has no `license` field.** The repository declares no licence in anything I read; add it before a release.
- **Usage doc.** `python/README.md` serves as the usage doc (install, CLI, library, tests) instead of a separate `python/docs/unipath.md`; the CLI flags are those of the Go tool.
- **Not done:** CI workflow, release process, a Windows run, `mypy` configuration (the type hints exist, but nothing runs a type checker).

