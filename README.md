# Unipath: universal path grammar (working draft)

Status as of 2026-12-02. Everything below was settled in discussion unless it appears under **Open items** at the end.

## 1. Model
 
A universal path is a chain of encapsulations. There are three types:

| Type | Meaning | Examples |
|---|---|---|
| `dev` | a physical or virtual device | disk, optical drive, USB stick, partition, logical volume |
| `dat` | a byte stream | file contents, a decompressed or decrypted stream |
| `ns` | a namespace mapping keys to data | filesystem, archive, S3 bucket, FTP tree |

- Encryption is not a type. A driver can decrypt at device level (dev to dev) or data level (dat to dat).
- There are no capability descriptors (access mode, unit size, length).
- An **element** is a driver, filters, and a path. **The path (or selector) selects what the next element consumes.**
- Data is the stream passing between elements. It is written as an element only as a transform (`dat+gzip:/`, `dat+gpg:/`, `dat+qcow2:/`) or as a bare `dat:` pass-through that carries properties of the bytes.
- A chain starts at a physical device, a remote namespace, or an anchor (section 3).

## 2. Valid transitions

| Step | Examples | Input to output |
|---|---|---|
| partition table, volume manager | gpt, mbr, lvm, luks | dev or dat to dev |
| filesystem, archive | ext4, ntfs, iso9660, zip, tar | dev or dat to ns |
| select (the path on an ns) | | ns to dat (implicit) |
| transform | gzip, gpg, qcow2, vmdk | dat to dat |
| root device | nvme, usb, dvdrom | none to dev |
| root remote namespace | s3, ftp | none to ns |

- There is no "attach image" step: a raw image is just data.
- A registry declares each driver's input and output types and validates chains. For example, `s3` can only be first, and an `ns` element mid-chain needs a non-root path because it must select data for the next element. Only the last element may end at a directory or a namespace root.

## 3. Syntax

Each element is a URI: `scheme ":" [ "//" authority ] path [ "?" query ]`.

- **Scheme** is `type+driver` (for example `dev+gpt`, `ns+iso9660`, `dat+gzip`). A bare `dat` is the pass-through.
- **Authority** is used only for a remote instance (bucket, `host:port`). It never carries credentials.
- **Path** is percent-encoded bytes. The first `/` is a delimiter and the rest is the name verbatim:
  - `ns+tar:/etc/passwd` is member `etc/passwd`
  - `ns+tar://etc/passwd` is member `/etc/passwd`
  - `ns+tar:/./etc/passwd` is member `./etc/passwd`
- **Device elements** always have the path `/`. Selection is by `id.*` keys.
- **Native name syntax goes in the path** wherever the namespace has it (NTFS `name:stream`, ISO `;1`, btrfs subvolumes as top-level directories). A filter is only for what the native path cannot say.
- **Query** is `key=value` pairs joined by `&`, keys sorted alphabetically, values percent-encoded.
- **Chain separator** is `#`. A raw `#` inside element data is written `%23`, so the fragment slot is consumed. Canonical form also encodes `'` as `%27`, so a whole chain can sit inside single quotes in a shell.
- **Normalization** uses percent-encoding rules only: decode unreserved characters, uppercase hex. There is no dot-segment or empty-segment collapsing.
**Anchor:** `unipath://<uuid>.<index-host>[/path]`

- A reference to an entity in the index, not an encapsulation element, so it has no `type+` prefix.
- It replaces everything before it in the chain.
- The path is interpreted by the entity's type: a name for an ns, empty for a dat.
- The host must be a DNS name, and the UUID is lowercase and hyphenated.
- A terminal anchor is valid, but resolving it needs the index.
**Representations:** a JSON/YAML array of element strings; in a shell, each element as a separate quoted argument; or a single string joined with `#`.

## 4. Forms and states

- **Canonical:**
  - `type+driver` is always present.
  - Every defaultable selecting filter is written explicitly.
  - Keys are sorted.
  - An empty path is written `/`.
  - Asserting, hint, and credential filters appear only when supplied.
  - A filter whose default is "none" is omitted.
- **Brief:**
  - Defaulted filters are dropped.
  - `type+` is dropped when the driver has a single output type.
  - An empty path `/` is omitted (`dvdrom:?...`).
  - Native URLs such as `s3://bucket/key` are accepted as roots.
- **States:** a path is *well-formed* (it parses), *resolved* (index facts filled in), or *canonical* (resolved and normalized). An absolute chain can be made canonical from the registry alone. An anchored chain needs the index. The index stores only canonical paths.
- Symbolic dynamic defaults (`last`, `latest`) are allowed in canonical form. Comparing a symbolic value with a bound one gives *unknown* until resolved.

## 5. Filters: four classes by prefix

| Class | Prefix | Role | Effect on equality |
|---|---|---|---|
| Selecting | `id.` | changes which object the path picks | decides *same* or *different* |
| Asserting | none | properties that corroborate or contradict | raises confidence or yields *conflict* |
| Hint | `hint.` | embedded identifiers, evidence about identity | corroborates |
| Credential reference | `cred.` | access references, never secrets | ignored |

Unknown filters degrade safely: an unrecognized unprefixed key is asserting, and an unrecognized `id.` key is selecting. `user.` and `extra.` prefixes do not exist.

### Selecting (`id.`)

A filter selects only if it changes which object is chosen **and** the namespace's native path syntax cannot express it.

- Device selector keys, per driver: `id.guid`, `id.index`, `id.uuid`, and so on.
- `id.session`: the optical recording session (each session has its own volume).
- `id.version`: for example an S3 object version.
- `id.occurrence`: for duplicate archive members (tar, zip). The default is `last`, as with a plain GNU tar extract.
Device selector keys that name the same object form an **alternate-key family** declared in the registry (gpt: guid, index; lvm: uuid, name). Any shared key that matches means *same*. Shared keys that disagree mean *conflict*. No shared key means *unknown* until resolved. A resolved canonical path carries every known key of the family.

Reserved for a later revision: `id.state` and `id.time`. Pins are not part of the path, and pinning is the index's job.

### Asserting (unprefixed)

- `hash`, `size`, `mtime`, `ctime`, `inode`
- Namespace facts: `case`, `encoding`, `view` (Joliet, Rock Ridge, 8.3 aliases), `ptype`
- Timestamps are the driver's native value, an integer by default. The driver interprets it, and a string is used only when the driver's native form is a string.
**`hash=algo:length:offset:value,...`**

- Canonical form always writes four fields, and an empty field means the default (length to the end of the stream, offset 0). A value like `0` is never written for a default.
- Brief form is `algo:value`, valid only for algorithms whose digests contain no colon.
- Entries are sorted by algorithm. Each (algorithm, length, offset) appears once.
- The meaning of a bare hash is defined by the driver and frozen once released. For `dat` it is the whole stream.
- An explicit range is counted in bytes from byte 0 of the element's output.
- A bare `dat:` describes the stream leaving the previous element. Hashes may also appear on `dev` and `ns` elements, with driver-defined meaning.


### Hints (`hint.`)

Embedded identifiers that are evidence, not identity, because clones copy them: `hint.serial`, `hint.model`, `hint.disc_id`, `hint.volume_id`, `hint.fs_uuid`, `hint.etag`, `hint.region`.

### Credential references (`cred.`)

Examples: `cred.keyid`, `cred.profile`, `cred.ref`, `cred.user`.

- References only, never secret material.
- The prefix is a convention marking sensitive values, so tools can redact them by default.
- Whether to store them is the user's decision.

## 6. Comparison

Path equality starts without filters: the chain of drivers, paths, and `id.*` filters. Asserting filters and hints then adjust confidence. The outcomes are:

- **different**
- **same**
- **corroborated** (asserting filters agree)
- **conflict** (asserting filters disagree, which usually means the content changed)
- **unknown** (non-canonical, so it cannot be decided until resolved)

## 7. Registry

Each driver declares:

- input and output types
- filter defaults, which are static
- alternate-key families
- hash scope, frozen once released
- native timestamp encoding
- notes on native name syntax
The registry is versioned. Stored paths are always canonical, so a changed default cannot alter their meaning.

## 8. Examples

### NVMe, GPT, ext4, zip inside

Canonical:

```text
dev+nvme:/?hint.model=Samsung%20SSD%20980&hint.serial=S64DNX0T123456
#dev+gpt:/?id.guid=5e2a9a6c-1f08-4b7d-8c41-0d52aa77f19b&id.index=2
#ns+ext4:/home/me/a.zip?inode=1310725&mtime=1764323998
#ns+zip:/docs/b.txt?id.occurrence=last
#dat:/?hash=md5:::<hex>,sha256:::<hex>&size=9120
```

Brief:

```text
nvme:?hint.model=Samsung%20SSD%20980&hint.serial=S64DNX0T123456#gpt:?id.guid=5e2a9a6c-1f08-4b7d-8c41-0d52aa77f19b&id.index=2#ext4:/home/me/a.zip?inode=1310725&mtime=1764323998#zip:/docs/b.txt#dat:?hash=md5:<hex>,sha256:<hex>&size=9120
```

### DVD, ISO9660, zip inside

Canonical:

```text
dev+dvdrom:/?hint.disc_id=<id>&hint.volume_id=BACKUP_2019&id.session=1
#ns+iso9660:/archives/a.zip?view=joliet
#ns+zip:/b.txt?id.occurrence=last
#dat:/?hash=crc32:::1a2b3c4d&size=9120
```

As a JSON array (brief elements):

```json
["dvdrom:?id.session=1", "iso9660:/archives/a.zip", "zip:/b.txt"]
```

In a shell, each element is one quoted argument:

```text
unipath resolve 'dvdrom:?id.session=1' 'iso9660:/archives/a.zip' 'zip:/b.txt'
```

### S3, gzipped tar

Canonical:

```text
ns+s3://bucket-x/logs/a.gz?hint.etag=%22<md5>%22&hint.region=eu-west-2&id.version=3HL4kqtJlcpXroDTDmJ&mtime=1764323998&size=48211
#dat+gzip:/
#ns+tar:/var/log/syslog?id.occurrence=last
#dat:/?hash=sha256:::<hex>&size=9120
```

Brief:

```text
s3://bucket-x/logs/a.gz?id.version=3HL4kqtJlcpXroDTDmJ#gzip:#tar:/var/log/syslog#dat:?hash=sha256:<hex>
```

### Anchored

```text
unipath://7f3a9c1e-4b2d-4c8e-9a51-2d6f0b8e13aa.idx.example.com/data/a.zip#zip:/b.txt
```

### Native name syntax in the path

```text
ns+ntfs:/Users/a/doc.txt:Zone.Identifier
ns+btrfs:/@home/me/a.txt
dat+gpg:/?cred.keyid=9F2C4A1E
```

## Open items

1. **Dynamic defaults:** symbolic values (`last`, `latest`) in canonical form is the working assumption.
2. **UUID minting:** whether derived entities get deterministic UUIDs (UUIDv5 of parent and canonical element) while physical roots are minted, or whether the index mints everything.
3. **Registry work:** hash scope and alternate-key families for every dev and ns driver.
4. **Not yet covered:** sequential devices such as tape (file-mark selection), and qcow2 backing files.
5. **Next topic:** the index, covering schema, storage at scale, and observations over time.
