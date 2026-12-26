# PLAN: `unipath` tool (path to unipath translator)

Status: implemented (see "Implementation notes" at the end for where the result differs from this plan). Grammar reference: [../../README.md](../../../README.md) (cited below as README §n).

## 1. Goal

`unipath <path>...` takes an ordinary path on the running system and prints the best-effort unipath for it:

1. Find the mount that holds the path, and from that the source device and file system. These give the `dev` and `ns` elements.
2. Walk the device stack down to a root device (partition, then disk, with loop, LUKS, LVM and md layers in between).
3. If the target is a regular file we can read, hash it and add `is.hash`, `is.size`, `is.mtime`, `is.inode` to the final `ns` element (README §5, §8).
4. Print the chain in canonical form (default) or brief form.

"Best effort" means: emit every fact we can establish, omit every fact we cannot, never guess, and report what was skipped. The tool never fabricates an identifier.

Target example, from README §8:

```
#dev+nvme:/?hint.model=Samsung%20SSD%20980&hint.serial=S64DNX0T123456
#dev+gpt:/?id.guid=5e2a9a6c-1f08-4b7d-8c41-0d52aa77f19b&id.index=2
#ns+ext4:/home/me/a.zip?is.inode=1310725&is.mtime=1764323998
```

## 2. Scope

In scope for v1:
- Linux (probing via `/proc` and `/sys`) and Windows (Win32 volume and disk APIs).
- Local block-device-backed file systems, plus network mounts mapped to native schemes where a codec is simple (`nfs`, `smb`).
- Whole-file hashing of regular files.
- Canonical and brief output, plus JSON output.

Out of scope for v1 (each can be a later plan):
- Looking inside archives or compressed files (no `ns+zip`, `dat+gzip` elements). The tool stops at the file on the file system.
- Entity UUID derivation. The UUIDv5 namespace constant is not yet defined in the README, and UUIDs belong to the index.
- Anchored paths, comparison, the index.
- macOS and BSD. They get a compiling stub that reports "unsupported platform" (see §7).
- Redaction or secret handling (README §5: out of scope). The tool never reads credentials. For a network mount it emits the user name as `cred.user` only if the mount table shows one, and never a password.

## 3. Decisions needed before coding

These are not settled in the README. Each has a default I will use unless told otherwise.

1. **Driver names the registry does not define (settled: names approved, lower case).** The README names `nvme`, `usb`, `dvdrom`, `gpt`, `lvm`, `luks`, `ext4`, `ntfs`, `iso9660`, `btrfs`, `s3`, `smb`. For SATA/SCSI, virtio, MMC, MBR, md, XFS, FAT, UDF I will use `sata`, `virtio`, `mmc`, `mbr`, `md`, `xfs`, `vfat`, `udf`. Driver and scheme names are always lower case, in the registry, the output, and the code. The tool embeds a small registry subset (§5) so renaming is a one-file change.
2. **Linux glibc vs musl.** With no cgo, one static binary runs on both. I plan pure Go (`CGO_ENABLED=0`), and will ship the same build under both names and verify it in a glibc and a musl container. Pure Go means no libudev or libblkid, so §6 reads sysfs, the udev database and the GPT directly. If you want a genuinely separate musl build (cgo plus musl-gcc), say so.
3. **Default hash set.** `sha256` only by default, with `--hash md5,sha1,sha256,crc32,...` to choose. The README examples use md5, sha256 and crc32.
4. **Timestamp encoding in `is.mtime` (settled).** README §5 says "the driver's native value, an integer". The example uses Unix seconds for ext4. For v1 each driver in the embedded registry declares its encoding. I will use Unix seconds for ext4, xfs, btrfs; for NTFS, settled: the native value is the Windows FILETIME integer (100 ns ticks since 1601-01-01 UTC), written as-is.
5. **What to print when no valid chain exists** (tmpfs, procfs, overlayfs with no device, FUSE with no known driver). Default: print the longest valid suffix chain we can (for example only `#ns+tmpfs:/path`), mark it partial in JSON, print a diagnostic, exit code 2. A chain must start at a root, so the partial output is explicitly not a valid unipath.
6. **Symlinks.** Default resolves symlinks in the argument path to the real file (so the unipath names the actual object). `--no-follow` keeps the final component unresolved.
7. **Go toolchain (settled: Docker).** `go` is not installed on this machine, so every build, test, vet and cross-compile runs in the official `golang:<pinned version>` image (Go 1.22 or later; exact pin chosen in milestone 0 and recorded in `go.mod` and `scripts/build.sh`). Nothing is installed on the host. The container runs as the invoking user (`--user $(id -u):$(id -g)`) with the repo mounted, plus named volumes for the module and build caches, so output files are not root-owned and rebuilds are fast. Only the module download step needs network access.

## 4. Output behavior

- Default output: canonical form (README §4): `type+driver` always present, defaultable selecting filters written explicitly, native keys first, annotation keys sorted, empty path written `/`.
- `--brief`: brief form (defaults dropped, `type+` dropped when the driver has one output type, native scheme spellings where a codec exists).
- `--json`: an array of results, one per input path: the chain as structured elements (scheme, driver, locator, filters), the rendered strings, the provenance of each fact (which source gave it), and diagnostics.
- Multiple paths: one result per path, in order. Exit code is 0 if every path produced a complete chain, 2 if any is partial, 1 on usage or hard error. `--strict` makes any missing optional fact an error.
- Diagnostics go to stderr in text mode, and into the JSON in JSON mode.

## 5. Package layout

```
go.mod                       module path chosen at step 0
cmd/unipath/main.go          flags, orchestration, exit codes
internal/grammar/            element model, parse-free renderer, canonical + brief forms
internal/encode/             percent-encoding rules, `'` -> %27, `#` -> %23, `~` key escaping
internal/registry/           embedded driver table (types, defaults, key families, timestamp encoding)
internal/probe/              Prober interface, shared types (Mount, DeviceNode, Facts)
internal/probe/linux/        build tag linux
internal/probe/windows/      build tag windows
internal/probe/stub/         every other platform
internal/gpt/                GPT header/entry parser (endianness explicit)
internal/mbr/                MBR partition table parser
internal/hash/               streaming multi-algorithm hasher
internal/chain/              builds a chain from probe results (device stack, loop recursion)
docs/                        README (grammar), plans/, usage docs written at the end
scripts/build.sh             build matrix and cross-compile check
```

`internal/grammar` only renders (the tool produces unipaths, it does not parse arbitrary ones in v1), but it must implement the full encoding rules because the output has to be canonical: normalize with percent-encoding rules only, uppercase hex, no dot-segment collapsing, the first `/` of an element path is the delimiter, and native keys that start with a reserved prefix or `~` get one extra leading `~`.

## 6. Probing

### 6.1 Shared pipeline

1. Resolve the argument: absolute path, symlinks per §3.6, record whether it is a regular file, directory, or other.
2. Find the mount containing it, giving the mount source, file system type, mount root offset and mount point.
3. Compute the path inside the namespace: the part of the real path below the mount point, mapped through the mount root offset for bind mounts, then converted to the file system's native name syntax (README §3, "Native name syntax goes in the path").
4. Map the file system type to an `ns` driver through the registry. Unknown types become a diagnostic plus a partial result.
5. Resolve the mount source to a device stack (below), building `dev` elements from the root up.
6. If the target is a readable regular file, gather file facts and hash (§6.4).
7. Assemble the chain and render it.

### 6.2 Linux

- **Mounts:** parse `/proc/self/mountinfo` (not `/etc/mtab`). Use fields root, mount point, fs type, source, and the `major:minor` field. Choose the longest mount-point prefix of the real path, and the last mount in the table when mounts are stacked on the same point. Handle mountinfo octal escapes (`\040`) and the `-` separator. Parsing takes a reader so tests feed generated text.
- **Device identity:** from `major:minor`, read `/sys/dev/block/MAJ:MIN` (a symlink into `/sys/devices/...`). Facts per node, all from sysfs and the udev database, never from `lsblk`/`blkid` subprocesses:
  - partition: `partition` file (index), parent disk via the path layout, start and size.
  - disk: `device/model`, `device/serial` or `serial`, NVMe `model`, `serial`, `wwid`; transport inferred from the device path (`nvme`, `ata`/`scsi`, `usb`, `virtio`, `mmc`, `sr`).
  - udev database `/run/udev/data/b<maj>:<min>` when present: `ID_PART_ENTRY_UUID`, `ID_PART_TABLE_TYPE`, `ID_FS_UUID`, `ID_SERIAL`, `ID_MODEL`. Optional enrichment, not required.
- **GPT/MBR:** if sysfs and udev lack the partition GUID, read the partition table directly from the parent disk node in `/dev` (read-only, first 34 sectors plus backup if needed). This needs permission, so on `EACCES` the tool omits `id.guid`, keeps `id.index`, and says why. Never requires root, but is more complete as root.
- **Layers:**
  - `dm-*`: read `dm/uuid`, `dm/name`, and `slaves/`. The `dm/uuid` prefix distinguishes `CRYPT-LUKS*` (`dev+luks`) from `LVM-*` (`dev+lvm`); other targets become a diagnostic.
  - `md*`: `md/` attributes and `slaves/` (driver `md`, phase 2).
  - `loop*`: read `loop/backing_file`. Recurse: translate the backing file's own path to a unipath chain, then continue with the partition table element. This follows README §2 ("a raw image is just data"). Recursion depth is capped.
- **Network and special mounts:** `nfs`/`nfs4` and `cifs` map to native schemes where the codec is straightforward (README §3 native schemes); `fuse.*` and `overlay` become partial results with a diagnostic unless the registry knows them; `tmpfs`, `proc`, `sysfs` etc. are partial per §3.5.
- **Case, encoding, view:** for ISO9660 add `is.view` only if the mount options (`norock`, `nojoliet`, `map`) make it determinable. Otherwise omit it.

### 6.3 Windows

All via `golang.org/x/sys/windows`, no cgo.

- **Volume:** `GetVolumePathName` for the mount point, `GetVolumeInformation` for the file system name and serial, `GetVolumeNameForVolumeMountPoint` for the volume GUID path.
- **Devices:** open the volume handle (query access only, no read) and call `IOCTL_VOLUME_GET_VOLUME_DISK_EXTENTS` to get disk number and offset; `IOCTL_STORAGE_QUERY_PROPERTY` for vendor, product and serial; `IOCTL_DISK_GET_DRIVE_LAYOUT_EX` for partition style, partition number, and the GPT partition GUID or MBR signature.
- **Path in the ns:** drop the drive letter, convert `\` to `/`, keep alternate data stream syntax (`name:stream`) in the path exactly as README §3 shows for NTFS.
- **UNC paths and mapped drives:** `\\host\share\...` maps to `smb://host/share/...` through the codec. The user name goes to `cred.user` if known, never a password.
- **Elevation:** do not require it. If a handle open is denied, omit what that handle would give and say so.
- **Long paths and reserved names:** use the `\\?\` form internally for opens.

### 6.4 File facts and hashing

- Only for a regular file that opens for reading. Directories, devices, sockets, pipes and unreadable files get no `is.hash` (diagnostic only; `is.inode` and `is.mtime` still appear if `stat` works).
- Streaming hash with a fixed buffer, one pass for all chosen algorithms (`io.MultiWriter` over the hashers). Use `crypto/md5`, `sha1`, `sha256`, `sha512`, `hash/crc32` from the stdlib.
- Encode as `is.hash=algo:length:offset:value,...` in canonical form with four fields: for a whole file, length and offset are empty (README §5). Entries sorted by algorithm. Brief form uses `algo:value`.
- `is.size` from `stat` after hashing, and compared with bytes actually read. If they differ (file changed during read), emit a diagnostic and omit the hash rather than report a torn one.
- `is.mtime` and `is.inode` from `stat` (Linux) or `GetFileInformationByHandle` (Windows). The mtime encoding comes from the registry (§3.4).
- A `--no-hash` flag skips hashing; `--max-bytes N` skips files above a size with a diagnostic. Hashing sparse or very large files is by design just slow, not special-cased in v1.

## 7. Cross-platform and cross-architecture rules

These keep the arm64 and other-arch builds compiling without being tested:

- Platform code only in files with `_linux.go` / `_windows.go` suffixes or `//go:build` tags, never in architecture-specific files.
- No cgo anywhere. `CGO_ENABLED=0` for every target.
- No `unsafe` struct layouts of kernel structures; no assumptions about `int` width or about the width of `syscall.Stat_t`/`Statfs_t` fields. Use `golang.org/x/sys/unix` (`unix.Major`, `unix.Minor`) and convert fields explicitly, because the field types differ by architecture.
- All on-disk parsing (GPT, MBR) uses `encoding/binary` with explicit `LittleEndian`.
- Sector size is read from the device (`queue/logical_block_size`, or the Windows geometry) and never assumed to be 512.
- A `stub` package so `GOOS=darwin`, `freebsd` and so on still compile, and report unsupported at run time.
- `scripts/build.sh` runs everything through Docker (§3.7) and has two modes:
  - **Release build (x64 only for now):** `linux/amd64` (published as `unipath-linux-glibc-amd64` and `unipath-linux-musl-amd64`, see §3.2), and `windows/amd64` (`unipath-windows-amd64.exe`).
  - **Compile-only check (no tests run):** `go build` and `go vet` for `linux/arm64`, `linux/riscv64`, `linux/386`, `windows/arm64`, `windows/386`, plus one unsupported OS (`darwin/arm64`) to prove the stub compiles. This catches the type-width and tag problems before anyone ships those targets.

## 8. Testing

All tests generate their own inputs. No committed disk images or golden captures.

- **Parsers get readers, not files:** mountinfo, udev data, sysfs attribute reads and GPT/MBR parsing take `io.Reader` or an `fs.FS`. Tests build fake `/proc` and `/sys` trees in a temp directory (a `--sysroot` flag, hidden, points the Linux prober at it), and write GPT/MBR images with a small fixture writer in the test code, including the backup header and a corrupt-CRC case.
- **Grammar:** table tests for escaping and canonical ordering: `'` and `#` in names, a native key that starts with `id.` or `~`, the `//etc/passwd` double-slash rule, empty path to `/`, and the brief-form rules. Checked against the README §3 and §4 examples.
- **Hashing:** generated files with known digests, a file that shrinks during the read, a zero-byte file, a file larger than the buffer.
- **Chain building:** fake stacks for plain partition, whole-disk filesystem, LUKS over partition, LVM over LUKS, loop over a file on a partition (recursion), and a cycle (depth cap).
- **Windows:** the Win32 calls sit behind an interface so the logic is tested on Linux with fakes. Real Windows runs are manual until a Windows runner exists.
- **Optional integration test, gated by an environment variable and root:** make a sparse file, attach a loop device, partition, format, mount, and check the result end to end. Skipped by default.
- **Container smoke test for §3.2:** run the one static binary in a glibc image (for example `debian:stable-slim`) and in `alpine`, also through Docker.

## 9. Milestones

0. Pick and pin the `golang` image version. Create `go.mod`, directory skeleton, `scripts/build.sh` that builds and runs `go vet`. Confirm the cross-compile matrix compiles an empty `main`.
1. `encode` and `grammar` packages with tests. This is the part that has to match README §3 and §4 exactly.
2. `registry` subset and the ns driver mapping. Resolve the open names in §3.1.
3. `hash` package and file facts; hashing of a plain file works with a hard-coded chain.
4. Linux mountinfo parsing and the mount-to-`ns` element, partial results for special file systems.
5. Linux device stack: partition and disk via sysfs and udev, GPT/MBR direct parse, root drivers for nvme, sata, usb, virtio, mmc, optical.
6. Layers: loop (with recursion), LUKS, LVM, md.
7. Windows prober.
8. JSON output, `--brief`, exit codes, diagnostics polish, `--strict`.
9. Cross-compile check for all listed targets, container smoke tests, release builds for x64.
10. Usage doc and README cross-links.

Milestones 1 to 5 yield a useful Linux tool for the most common case (file on a partition of a disk). Everything after builds on that.

## 10. Risks and open questions

- **Registry gaps:** several driver names and all hash scopes for dev and ns elements are still undefined in the README. The tool emits only `is.hash` on the final `ns` element in v1, whose scope (the file's whole content stream) is unambiguous.
- **Partition GUID without privilege:** a non-root user on a system with no udev data gets `id.index` but no `id.guid`. The unipath is then still valid but less identifying. This is a documented limitation, not an error.
- **Device hints for virtual disks:** VMs and USB bridges often report generic or empty model and serial strings. Emit `hint.*` only when non-empty, and never synthesize.
- **Moving targets:** a path can change between probing the mount and hashing. Mitigated by opening the file once, taking `stat` on the open handle, and checking size after the read (§6.4).
- **Overlay, btrfs subvolumes, bind mounts:** the mount source may not name a block device. btrfs subvolumes should go in the path as top-level directories (README §3); bind mounts need the mountinfo root offset. Both need test cases before they are trusted.

## 11. Implementation notes

Where the implementation differs from, or goes beyond, the plan above:

- **Hash placement.** The plan said `is.hash` goes on the final `ns` element. The tool follows the README §8 examples instead: the `ns` element carries `is.inode` and `is.mtime`, and a trailing bare `dat:` element carries `is.hash` and `is.size`. With `-no-hash` or `-max-bytes` the `dat:` element keeps only `is.size`.
- **Extra driver names.** `scsi` (SCSI/SAS disks that are not ATA or USB), `disk` (generic fallback for an unknown transport, with a warning), `md`, `luks`, `lvm`, `nfs` (native scheme, `nfs://host/export/path`), and `hint.signature` on `dev+mbr` (the MBR disk signature). All lower case.
- **Package layout.** `internal/chain` was folded into `internal/probe` (`probe.Finish` adds the file facts). `internal/testfix` holds the generated GPT/MBR fixture writers. `scripts/dgo` is the Docker wrapper that `scripts/build.sh` uses.
- **Compile-only targets** also include `linux/arm`, `linux/ppc64le`, `linux/s390x` (big-endian), and `freebsd/amd64`, in addition to the list in §7.
- **Not verified on real hardware:** the Windows prober (compile-checked and its mapping logic unit-tested on Linux only), and every non-x64 target (compile-only, by design).
- **Not covered by tests:** reading a partition table from a real raw disk device (covered with generated images through the fake environment), and the md and multipath layers beyond their sysfs mapping.
- **Subcommands and GNU flags.** The command is `unipath <command>`; the translation described in this plan is `unipath resolve`, so that further subcommands (such as an index) can be added. Flags use GNU conventions through `spf13/pflag`: `--word`, `-w`, combined short flags, and `--` to end flags. The plan's `--brief`, `--json`, `--strict` and so on are unchanged; short forms are `-b -j -l -n -P -s -v`.
- **Location.** All Go-specific files, including this plan, the Docker build files and the build scripts, live under `golang/` so the repository can also hold other implementations. Paths in this plan (`cmd/`, `internal/`, `scripts/`, `docs/`) are relative to `golang/`. The GitHub workflow stays in the repository's `.github/workflows/` (the only place GitHub reads it) as `golang-build.yml` (later replaced by `build-release.yml`, which also builds the Python wheel).
