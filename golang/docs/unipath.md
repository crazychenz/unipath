# unipath: usage

`unipath` is a command with subcommands. Today there is one, `resolve`; more (such as an index) will be added as further subcommands.

```
unipath <command> [flags] [args]
unipath help [command]
unipath --version
```

## unipath resolve

`unipath resolve` translates a path on the running system into a unipath (grammar: [../README.md](../../README.md)).
It reads the mount table to find the device and file system, walks the device stack down to a root device,
and, for a readable regular file, hashes the content.

```
$ unipath resolve README.md
dev+nvme:/?hint.model=CT2000P310SSD2&hint.serial=24364B19D7C0#dev+gpt:/?id.guid=8b51517d-4230-451a-9ffa-43060e0986c5&id.index=3#dev+lvm:/?id.name=ityssd_vg/data&id.uuid=dyIJ1j-iiiL-iTe2-M30t-zj6v-LnfK-IV1Sts#ns+ext4:/thirdparty-ws/unipath/README.md?is.inode=72789455&is.mtime=1796248253#dat:/?is.hash=sha256:::c837603d...&is.size=16936
```

The chain is root first:

| Element | Source |
|---|---|
| `dev+<transport>` (`nvme`, `sata`, `scsi`, `usb`, `virtio`, `mmc`, `dvdrom`, generic `disk`) | the whole-disk device: model and serial as `hint.*` |
| `dev+gpt` / `dev+mbr` | the partition: `id.guid`, `id.index` (GPT) or `id.index`, `hint.signature` (MBR) |
| `dev+luks`, `dev+lvm`, `dev+md` | device-mapper and md layers, with their UUIDs |
| `ns+<fs>` | the file system and the path inside it; `is.inode`, `is.mtime` |
| `dat:` | for a regular file: `is.hash` and `is.size` of the whole content |

A loop device is followed to the file backing it: the backing file's own chain (up to its `ns` element) comes first, because a raw image is just data.

### Flags

Flags follow GNU convention: `--word` for the long form, `-w` for a single-letter short form, short flags can be combined (`-bl`), a value is given as `--hash=md5` or `--hash md5`, flags may come after the paths, and `--` ends flag parsing (so a path may begin with a dash).

| Flag | Meaning |
|---|---|
| `-b`, `--brief` | brief form (defaults dropped, `type+` dropped, `algo:value` hashes) |
| `-j`, `--json` | JSON array, one result per path, with each element's filters and the source of each fact |
| `-l`, `--lines` | one element per line |
| `--hash a,b` | algorithms: md5, sha1, sha256, sha512, crc32 (default sha256) |
| `-n`, `--no-hash` | do not read file contents (the `dat:` element then carries only `is.size`) |
| `--max-bytes N` | skip hashing files larger than N bytes |
| `-P`, `--no-follow` | name a final symlink itself instead of its target |
| `-s`, `--strict` | any warning becomes an error (exit status 1) |
| `-v`, `--verbose` | also print informational diagnostics |
| `-h`, `--help` | show help |

At the top level, `-V`/`--version` prints the version.

### Best effort

Facts that cannot be established are omitted, never guessed, and reported on stderr (or in the JSON `diagnostics`).
Examples: a partition GUID when neither udev data nor read access to the disk is available (the chain keeps `id.index`),
a hash when the file cannot be opened or was replaced or changed before it was read to the end.

Exit status: `0` every chain complete; `2` some chain is **partial**; `1` usage error, unreadable path, or a warning under `--strict`.

A chain is partial when steps are missing, so it is not a valid unipath. Its start is missing for mounts with no block device
behind them (tmpfs, proc, overlay, FUSE). `dev+unknown:/` stands for a step missing in the middle: a partition of an unknown kind,
an unknown device-mapper target, or a volume that spans several devices.
The tool still prints the longest chain it can establish, for example `ns+tmpfs:/file?...`.

Network mounts become native schemes: cifs/smb3 to `smb://host/share/path` (with `cred.user` if the mount names one, never a password) and nfs to `nfs://host/export/path`.

### Platforms

- **Linux:** `/proc/self/mountinfo`, sysfs, the udev database (`/run/udev/data`) when present, and the partition table read directly from the disk when readable. No root is needed, but results are fuller as root. No helper programs are run.
- **Windows:** volume and disk IOCTLs (`IOCTL_VOLUME_GET_VOLUME_DISK_EXTENTS`, `IOCTL_STORAGE_QUERY_PROPERTY`, `IOCTL_DISK_GET_DRIVE_LAYOUT_EX`). UNC paths and mapped drives become `smb://`. NTFS `is.mtime` is a FILETIME integer. Written against the Win32 documentation and compile-checked, but not yet run on a Windows machine.
- Everything else compiles and reports "unsupported platform".

## Building

From the `golang/` folder, everything runs in the pinned Go container (`golang:1.26-bookworm`); nothing is installed on the host.

```
scripts/build.sh test       go vet and go test
scripts/build.sh release    x64 binaries into dist/ (linux glibc, linux musl, windows)
scripts/build.sh check      compile-only build and vet for arm64, riscv64, 386, arm, ppc64le, s390x, windows/arm64, windows/386, darwin, freebsd
scripts/build.sh smoke      run the Linux binary in a glibc (debian) and a musl (alpine) container
scripts/build.sh image      build the Docker image unipath:<version> (see [../README.md](../README.md), "Docker image")
scripts/build.sh all
```

The binaries are pure Go (`CGO_ENABLED=0`) and static, so the glibc and musl Linux builds are the same file under two names.

An optional end-to-end test against the real kernel (loop device, mkfs.ext4, mount) runs only with `UNIPATH_INTEGRATION=1` as root:

```
docker run --rm --privileged -v "$PWD:/src" -w /src -e UNIPATH_INTEGRATION=1 golang:1.26-bookworm \
  sh -c 'apt-get update -qq && apt-get install -y -qq e2fsprogs mount util-linux && go test -run Integration ./internal/probe/linux'
```
