# Prior art: dfVFS, UEFI device paths, KDE sub-URLs

Research notes, 2026-12-02. They compare three existing systems with the draft in [README.md](README.md) to find what unipath should reuse and what it adds.

Verification:

- **dfVFS:** checked against its `main` branch source and its documentation.
- **UEFI:** checked against the EDK2 reference implementation. The UEFI specification site blocked automated access, so section numbers and wording from the spec itself are from memory.
- **KDE:** checked against the KDE 2.1 and 3.5 API documentation.

Statements that were not verified are marked *unverified*.

## 1. dfVFS

### Overview

dfVFS (Digital Forensics Virtual File System) is the layered file-access library behind Plaso/log2timeline. It is Python, licensed under Apache 2.0, and hosted at github.com/log2timeline/dfvfs. Most format support comes from the libyal C libraries (libewf, libvshadow, libluksde, libfsntfs, ...), which are separate projects. Their licenses (LGPL, *unverified*) apply to anything that ships them.

Its central object is the **path specification**: one layer of access, with a **type indicator**, type-specific attributes, and a `parent` path specification. Every type except `OS`, `FAKE` and `MOUNT` requires a parent. A full path spec is therefore a chain from the operating system's view of the source down to the file.

### Type indicators

These come from `dfvfs/lib/definitions.py`. The unipath column is the mapping proposed in this note.

| dfVFS category | Type indicators | unipath type |
|---|---|---|
| Root | `OS` (a file or device the host OS can open), `FAKE` (testing), `MOUNT` (a named, registered path spec) | root `dev` / `dat`, anchor |
| Storage media image | `RAW`, `EWF`, `QCOW`, `VHDI`, `VMDK`, `PHDI`, `MODI` | `dat` to `dev` (or `dat` transform) |
| Volume system | `GPT`, `APM`, `TSK_PARTITION` (MBR etc.), `LVM`, `APFS_CONTAINER`, `CS` (Core Storage), `VSHADOW` (VSS) | `dev` to `dev` |
| Encrypted volume | `BDE` (BitLocker), `LUKSDE`, `CS` (FileVault 2) | `dev` to `dev` |
| File system | `APFS`, `EXT`, `FAT`, `HFS`, `NTFS`, `XFS`, `TSK`, `KERAMICS` | `dev`/`dat` to `ns` |
| Archive | `TAR`, `ZIP`, `CPIO` | `dat` to `ns` |
| Stream | `GZIP`, `BZIP2`, `XZ`, `COMPRESSED_STREAM`, `ENCODED_STREAM`, `ENCRYPTED_STREAM`, `DATA_RANGE` | `dat` to `dat` |
| Other | `SQLITE_BLOB` (a BLOB in a table row) | `dat` to `ns` (unipath has nothing like it yet) |

dfVFS has no remote types: no S3, HTTP, FTP or SMB. Everything starts from `OS`.

### Attributes

The factory's `PROPERTY_NAMES` define the full attribute vocabulary:

- **Location and identity:** `location`, `inode`, `identifier`, `mft_entry`, `mft_attribute`, `data_stream`.
- **Volumes:** `part_index`, `start_offset`, `volume_index`, `store_index`. The GPT layer also has `entry_index`.
- **Streams:** `compression_method`, `encoding_method`, `range_offset`, `range_size`.
- **Encryption:** `cipher_mode`, `encryption_method`, `initialization_vector`, `key`.
- **Credentials:** `password`, `recovery_password`, `startup_key`.
- **SQLite:** `table_name`, `column_name`, `row_index`, `row_condition`.

Partitions are addressed with a synthetic location such as `/p1`, an index, or both. The GPT path spec has only `location` and `entry_index`. **It has no partition GUID attribute.**

### Serialization and equality

There are two forms:

- **JSON:** each spec is an object with `"__type__": "PathSpec"`, its type indicator and attributes, and a nested `"parent"` object.
- **Comparable string:** one line per layer, outermost first, in the form `type: <TYPE>, <attr>: <value>, ...`. `__eq__` and `__hash__` use this string.

An illustrative chain (not executed) for a file inside a zip on ext4 in GPT partition 2 of an image:

```text
type: OS, location: /cases/disk.raw
type: RAW
type: GPT, location: /p2
type: EXT, location: /home/me/a.zip
type: ZIP, location: /docs/b.txt
```

Equality is exact string equality of the whole chain. This has two consequences:

- Two specs that reach the same file differently, for example by `inode` in one and `location` in the other, compare **unequal**.
- There are no hashes, no confidence levels and no notion of corroboration.

### Credentials

Encryption layers accept `password`, `key`, `recovery_password` and similar as attributes. The documentation recommends supplying them through the **credentials manager / key chain** instead, which is keyed by path spec.

### Overlap with unipath

| unipath concept | dfVFS counterpart | Notes |
|---|---|---|
| Chain of elements, outermost first | Parent chain; comparable string lists outermost first | Same model, same order. |
| `type+driver` | Type indicator | dfVFS has no `dev`/`dat`/`ns` type in the name, but its categories map onto them (table above). |
| Registry declaring input/output types | Type-indicator sets in `definitions.py`, the analyzer, and the source scanner | dfVFS also *detects* layers (signature scanning). unipath has no detection step. |
| Path on an `ns` | `location` | Same role. |
| `id.index`, `id.guid` (alternate-key family) | `part_index` / `entry_index`, `location: /pN`, `start_offset` | dfVFS has no GPT GUID, so unipath's `id.guid` is an addition. |
| `is.inode` (asserting) | `inode`, `mft_entry` (addressing) | **Different classification.** dfVFS treats the inode as an address and includes it in equality. unipath treats it as corroborating evidence. |
| NTFS `name:stream` in the path | Separate `data_stream` attribute | unipath puts native syntax in the path. dfVFS splits it out. |
| `id.version`, reserved `id.state` | `VSHADOW` with `store_index` | dfVFS models a snapshot as a volume layer. unipath could do the same (`dev+vss:/?id.index=N`) and keep `id.state` reserved. |
| `dat+gzip`, `dat+gpg` | `GZIP`, `ENCRYPTED_STREAM` | Same. |
| (none) | `DATA_RANGE` (`range_offset`, `range_size`) | **Gap in unipath:** no element for an offset/length slice of a stream (carving, embedded images). |
| (none) | `SQLITE_BLOB` | Gap: databases as namespaces. |
| `cred.*` references, never secrets | Credential attributes allowed; key chain recommended | Same intent. unipath enforces it. dfVFS only recommends it. |
| Anchor `unipath://<uuid>.<host>` | `MOUNT` with `identifier` | Similar: a named stand-in for a registered chain prefix. |
| Native URL roots (`s3:`, `https:`) | none | unipath addition. |
| Asserting/hint filters, comparison outcomes | none | unipath addition. |
| URI string form, canonical/brief forms | JSON and comparable string only | unipath addition. |

### Takeaways

- dfVFS is the most complete prior art for the `dev`/`dat`/`ns` part of the chain. Its type list is a ready-made driver checklist for open item 3 in README.md.
- A lossless conversion from unipath to dfVFS (for local, non-remote chains) would make dfVFS a working resolver for unipath with little new code.
- unipath should decide two things explicitly:
  - whether to add a `dat` range element, like dfVFS's `DATA_RANGE`;
  - whether to keep inode as asserting or allow it as an alternate key alongside the path.

## 2. UEFI device paths

### Overview

A UEFI **device path** is a binary list of **nodes**, each with `Type`, `SubType` and `Length`, ending with an End node. The node types are:

- **Hardware:** PCI, memory-mapped, vendor.
- **ACPI:** `PciRoot`, ...
- **Messaging:** `NVMe`, `Sata`, `USB`, `Scsi`, `MAC`, `IPv4`, `Uri`, ...
- **Media:** `HD`, `CDROM`, file path, `Fv`, ...
- **BIOS Boot Specification.**

Firmware uses device paths to name boot targets in `Boot####` variables.

The UEFI specification also defines a **text representation**, which `EFI_DEVICE_PATH_TO_TEXT_PROTOCOL` produces:

- nodes are written as `Name(arg,...)`;
- nodes are joined with `/`;
- a media file path node is the path itself, written with backslashes.

The text node formats used below are from EDK2's `DevicePathToText.c`:

| Node | Text form |
|---|---|
| PCI root | `PciRoot(0x%x)` |
| PCI | `Pci(dev,fn)` |
| NVMe | `NVMe(nsid,EUI-64)`, e.g. `NVMe(0x1,00-25-38-5B-31-B0-12-34)` |
| SATA | `Sata(port,multiplier,lun)` |
| USB | `USB(port,interface)`, `UsbWwid(vid,pid,interface,"serial")` |
| GPT partition | `HD(index,GPT,<guid>,start,size)` |
| MBR partition | `HD(index,MBR,0x<disk signature>,start,size)` |
| El Torito | `CDROM(entry,start,size)` |
| Network | `MAC(...)`, `IPv4(...)`, `Uri(<url>)` |

An illustrative full path:

```text
PciRoot(0x0)/Pci(0x1D,0x0)/NVMe(0x1,00-25-38-5B-31-B0-12-34)/HD(2,GPT,5e2a9a6c-1f08-4b7d-8c41-0d52aa77f19b,0x100800,0x1F400000)/\EFI\BOOT\BOOTX64.EFI
```

Text conversion has two flags:

- **`DisplayOnly`** gives a shorter form. For example, `HD(2,GPT,<guid>)` drops start and size, and `CDROM(entry)` drops its extent.
- **`AllowShortcuts`** permits abbreviated node names.

The spec also defines **short-form device paths** (*unverified*). A boot option may start at an `HD(...)` node, or at a USB WWID, file-path or URI node, without the hardware prefix. Firmware then finds the partition by its signature (the GPT GUID) on whatever disk it is attached to.

### Overlap with unipath

| unipath concept | UEFI counterpart | Notes |
|---|---|---|
| Chain of `dev` elements | Node list joined by `/` | Same idea for the device half of the chain. |
| `dev+gpt:/?id.guid=...&id.index=2` (alternate-key family) | `HD(2,GPT,<guid>,start,size)` | UEFI carries index and GUID together, as unipath's resolved canonical form does. Start and size act like unipath asserting filters. |
| MBR partition | `HD(n,MBR,0x<disk signature>,...)` | A precedent for using the MBR disk signature as an `mbr` selector or hint. |
| `hint.serial` on `nvme` | `NVMe(nsid,EUI-64)`, `UsbWwid(...,"serial")` | UEFI uses stable device identifiers directly in the node. unipath should decide whether NVMe namespace ID and EUI-64 are `id.` (selecting) or `hint.`. The EUI-64 is not copied by cloning a disk, so it is stronger than `hint.serial`. |
| Brief vs canonical form | `DisplayOnly` vs full text | Same split: the short form drops facts that aren't needed to identify the target. |
| Anchor, or a chain that starts mid-way | Short-form device path starting at `HD(...)` | **Design input:** firmware treats the GUID as identity and the hardware prefix as location. unipath could allow a chain to start at `dev+gpt:/?id.guid=...` (a "found anywhere" root) instead of requiring `nvme:` first. |
| Native URL roots | `Uri(<url>)` | A precedent for embedding a whole foreign URL in one element. |
| `ns` and archives | File path node ends the chain | No overlap. UEFI stops at the filesystem and never looks inside files. |

### Takeaways

- The `HD()` node is direct precedent for README §5's alternate-key family. Cite it.
- Short-form device paths answer a question unipath has not asked yet: is the physical root part of identity? UEFI says no for partitions with a GUID. unipath's NVMe example puts serial and model in `hint.`, which is consistent with that answer. Allowing a GUID-rooted chain would make it explicit.
- UEFI device paths describe hardware topology (PCI slot, port). unipath deliberately does not encode topology, and should say so in the README.

## 3. KDE sub-URLs

### Overview

In KDE 2 and 3, the `KURL` class (later `KUrl`) supported **nested URLs**: a chain of URLs joined with `#`, outermost first, each later part acting as a "filter protocol" over the one before. The canonical documentation example is:

```text
file:///home/weis/kde.tgz#gzip:/#tar:/kdebase
```

The API:

- **`KURL::split()`** turns a nested URL into a list of URLs.
- **`KURL::join()`** reverses it: "Only the first URL may have a reference. This reference is considered to be HTML-like and is appended at the end of the resulting joined URL."
- **`hasSubURL()`** tests for sub-URLs without validating them.
- **`isLocalFile()`** is true only for "a plain local file" with "no filter protocols attached".
- **`hasRef()`** returns true for `http://www.kde.org/kdebase.tar#tar:/README`, because the sub-URL occupies the fragment.
- **Navigation:** `cd("..")` "won't strip protocols". Going up acts on the right-most URL first and strips it only when that URL cannot go higher. From `file:/home/x.tgz#gzip:/#tar:/`, going up lands in `file:/home`.

The fragment was shared between two meanings. A trailing HTML reference had to be told apart from a sub-URL, and the documented behavior for `http://www.kde.org#tar:/kde/README.html#ref1` differs between KDE versions: KDE 3.5 attaches `#ref1` to both split parts. A literal `#` in a file name had to be written `%23`.

### Fate

*Unverified:*

- KDE Frameworks 5 replaced `KUrl` with Qt's `QUrl`. `KUrl` survives only in the `kdelibs4support` porting aid.
- Current KIO archive workers (`tar:`, `zip:` in kio-extras) put the archive path and the inner path into one URL path, for example `tar:/home/me/a.tar.gz/dir/file`, and find the boundary by probing the filesystem.

The `#` chain syntax is no longer in active use.

### Overlap with unipath

| unipath concept | KDE sub-URLs | Notes |
|---|---|---|
| Chain separator `#`, outermost first | Same | unipath's chain syntax is essentially KDE's. |
| `dat+gzip` as an element with an empty path | `gzip:/` as a filter protocol | Same. |
| `ns+tar:/path` | `tar:/path` | Same. |
| `#` reserved, raw `#` written `%23` | `%23` for literal `#`; fragment still overloaded | unipath fixes KDE's ambiguity: it consumes the fragment slot completely, so there is no HTML reference to tell apart. |
| Typed elements, registry validation | None. Any protocol could follow any other. | unipath addition. |
| Filters, identity, comparison | None | unipath addition. |
| JSON-array and per-argument representations | `split()` / `join()` lists | Same idea. unipath standardizes the list forms. |

### Takeaways

- The joined chain string is not a single valid RFC 3986 URI. Generic URL parsers (QUrl, browsers, `urllib`) treat everything after the first `#` as one opaque fragment. KDE moved off sub-URLs when it adopted QUrl, likely for this reason (*unverified*). unipath faces the same risk, so its JSON-array and per-argument forms should be the primary interchange format. The joined string is for display and storage.
- KDE's ambiguous trailing `#ref1` is a warning. Do not reintroduce any fragment-like suffix to unipath elements.
- KDE defined navigation over the chain (go up within the right-most element, then pop it). unipath does not, and probably should.

## Summary

| | dfVFS | UEFI device paths | KDE sub-URLs | unipath (draft) |
|---|---|---|---|---|
| Layered chain | yes | devices only | yes | yes |
| Devices, partitions, volumes | yes | yes | no | yes |
| Filesystems, archives, streams | yes | filesystem leaf only | yes | yes |
| Remote roots (S3, HTTP) | no | `Uri()` node only | via KIO protocols | yes |
| Text/URI form | comparable string, JSON | yes (`/`-joined nodes) | yes (`#`-joined URLs) | yes |
| Short/display form | no | yes | no | yes (brief) |
| Alternate keys (index plus GUID) | no | yes, in one node | no | yes |
| Identity vs evidence (hints, assertions) | no | implicit in short form | no | yes |
| Comparison with confidence outcomes | no (exact string) | no | no | yes |
| Index and anchors | `MOUNT` only | no | no | yes |

None of the three covers what unipath sets out to do. dfVFS comes closest in scope and should be the reference for the driver registry. UEFI is the precedent for device identity. KDE is the precedent for the syntax, and its history is a caution about overloading the URL fragment.

## Candidate changes to README.md

1. Add a `dat` range element (offset, length), like dfVFS `DATA_RANGE`.
2. Decide whether `inode` and `mft_entry` stay asserting or become alternate keys with the path.
3. Model VSS and similar snapshots as a `dev` layer, like dfVFS `VSHADOW`.
4. Consider GUID-rooted chains, like UEFI short-form device paths.
5. Classify NVMe EUI-64 and namespace ID as `id.` or `hint.`.
6. Make the JSON-array form the primary interchange format.
7. Define chain navigation ("up").
8. Add an open item for converting to and from dfVFS path specs.

## Sources

- dfVFS source, `main` branch: `dfvfs/lib/definitions.py`, `dfvfs/path/path_spec.py`, `dfvfs/path/gpt_path_spec.py`, `dfvfs/path/tsk_partition_path_spec.py`, `dfvfs/path/ntfs_path_spec.py`, `dfvfs/path/factory.py`, `dfvfs/serializer/json_serializer.py`, `dfvfs/credentials/keychain.py`, `LICENSE` (github.com/log2timeline/dfvfs)
- dfVFS documentation: [Path specifications](https://dfvfs.readthedocs.io/en/latest/sources/Path-specifications.html), [Supported formats](https://dfvfs.readthedocs.io/en/latest/sources/Supported-formats.html)
- EDK2 `MdePkg/Library/UefiDevicePathLib/DevicePathToText.c` (github.com/tianocore/edk2)
- UEFI Specification 2.10, chapter 10 "Device Path Protocol" ([uefi.org](https://uefi.org/specs/UEFI/2.10/10_Protocols_Device_Path_Protocol.html), not retrievable during this research)
- [KDE 3.5 KURL class reference](https://api.kde.org/legacy/3.5-api/kdelibs-apidocs/kdecore/html/classKURL.html)
- [KDE 2.1 KURL class reference](https://api.kde.org/legacy/2.1-api/classref/kdecore/KURL.html)
- [KF5 kdelibs4support `kurl.h`](https://code.woboq.org/qt5/kf5/kdelibs4support/src/kdecore/kurl.h.html) (not retrievable during this research)
