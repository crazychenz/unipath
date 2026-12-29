# Unipath: universal path grammar (working draft)

Status as of 2026-12-02. Everything below was settled in discussion. Ideas not yet adopted are under **Potential future features** at the end.

Implementations live in subfolders: [golang/](golang/README.md) holds the Go `unipath` command-line tool that produces these paths (usage: [golang/docs/unipath.md](golang/docs/unipath.md)); [python/](python/README.md) holds a pure-Python library and `unipath` command (package `thirdparty.unipath`) that builds, parses and resolves unipaths, with the differences from the Go tool in [docs/notes/golang-v-python.md](docs/notes/golang-v-python.md).

## 1. Model
 
A universal path is a chain of encapsulations. There are three types:

| Type | Meaning | Examples |
|---|---|---|
| `dev` | a physical or virtual device | disk, optical drive, USB stick, partition, logical volume |
| `dat` | a byte stream | file contents, a decompressed or decrypted stream |
| `ns` | a namespace mapping keys to data | filesystem, archive, S3 bucket, FTP tree |

- Encryption is not a type. A driver can decrypt at device level (dev to dev) or data level (dat to dat).
- There are no capability descriptors (access mode, unit size, length).
- An **element** is a driver, a locator, and annotations. The locator is the path plus any native query keys (section 3). Annotations are unipath's own prefixed filters (section 5). **The locator (or selector) selects what the next element consumes.**
- Data is the stream passing between elements. It is written as an element only as a transform (`dat+gzip:/`, `dat+gpg:/`) or as a bare `dat:` pass-through that carries properties of the bytes.
- A chain starts at a physical device, a remote namespace, or an anchor (section 3).

## 2. Valid transitions

| Step | Examples | Input to output |
|---|---|---|
| partition table, volume manager | gpt, mbr, lvm, luks | dev or dat to dev |
| filesystem, archive | ext4, ntfs, iso9660, zip, tar | dev or dat to ns |
| select (the path on an ns) | | ns to dat (implicit) |
| transform | gzip, gpg | dat to dat |
| disk image format | qcow2, vmdk | dat to dev |
| root device | nvme, usb, dvdrom | none to dev |
| root remote namespace | s3, ftp | none to ns |

- There is no "attach image" step: a raw image is just data.
- **Unknown step:** `dev+unknown:/` stands where a program that builds a chain knows that there is something between two elements, and can't say what: a partition table of an unknown kind, or a volume on more than one device. It is written only between elements; a chain whose beginning is missing starts with something that isn't a root, which shows by itself. A chain with this step is never valid, has no identity (section 4), and is *unknown* in every comparison (section 6).
- A registry declares each driver's input and output types and validates chains. For example, `s3` can only be first, and an `ns` element mid-chain needs a non-root path because it must select data for the next element. Only the last element may end at a directory or a namespace root.

## 3. Syntax

Each element is a URI: `scheme ":" [ "//" authority ] path [ "?" query ]`.

- **Scheme** is `type+driver` for unipath-defined drivers (for example `dev+gpt`, `ns+iso9660`, `dat+gzip`). A bare `dat` is the pass-through.
  - A scheme is split at `+` only when the part before it is `dev`, `dat` or `ns`, so native schemes such as `git+ssh` stay whole.
  - A native scheme (see **Native schemes** below) is always written under its own name, with no `type+`.
  - Driver names and native scheme names share one registry namespace.
- **Authority** is used only for a remote instance (bucket, `host:port`). It never carries credentials. A native URL's userinfo is moved out by its codec: the user name becomes `cred.user` and any password is dropped.
- **Path** is percent-encoded bytes. The first `/` is a delimiter and the rest is the name verbatim:
  - `ns+tar:/etc/passwd` is member `etc/passwd`
  - `ns+tar://etc/passwd` is member `/etc/passwd`
  - `ns+tar:/./etc/passwd` is member `./etc/passwd`
- **Device elements** always have the path `/`. Selection is by `id.*` keys.
- **Native name syntax goes in the path** wherever the namespace has it (NTFS `name:stream`, ISO `;1`, btrfs subvolumes as top-level directories). A filter is only for what the native path cannot say.
- **Query** is `key=value` pairs joined by `&`, values percent-encoded. It holds two kinds of key:
  - **Native keys** have no reserved prefix. They belong to the locator and are always selecting. Their order and repetition are preserved exactly.
  - **Annotation keys** start with a reserved prefix: `id.`, `is.`, `hint.` or `cred.` (section 5). In canonical form they follow all native keys, sorted alphabetically.
- **Reserved prefixes are a closed set**, fixed by this grammar and not by the registry. Adding one would be a grammar revision, not a registry update.
- **Escaping native keys:** a native key that starts with a reserved prefix or with `~` is written with one extra leading `~`:
  - native `id.x=1` is written `~id.x=1`
  - native `~a=1` is written `~~a=1`
  - A parser removes exactly one leading `~` from any key that starts with `~` and treats the key as native.
  - `~` is an unreserved character, so normalization leaves it untouched.
  - The codec removes the escape when it converts the element back to the native string.
- **Chain separator** is `#`. A raw `#` inside element data is written `%23`, so the fragment slot is consumed. Canonical form also encodes `'` as `%27`, so a whole chain can sit inside single quotes in a shell.
- **Normalization** uses percent-encoding rules only: decode unreserved characters, uppercase hex. There is no dot-segment or empty-segment collapsing. A native scheme's codec may add scheme-specific normalization of the locator (for example, lowercasing a DNS host).

**Native schemes:** an existing URL scheme (`s3`, `https`, `ftp`, `smb`, ...) is used directly as an element. Its registry entry declares its type like any driver and supplies a **codec** that:

- Converts between the tool's own spelling and the element. The round trip is exact for ordinary names. Characters the scheme treats literally but RFC 3986 does not are percent-encoded in the element and restored on the way out. For example, the AWS CLI treats `?`, `#` and `%` in an `s3://` key as literal characters, so the element writes them as `%3F`, `%23` and `%25`.
- Normalizes the locator for comparison.
- Moves credentials out of the authority into `cred.*`.
- Drops client-side fragments. An HTTPS `#frag` never selects bytes.
- Reports native query keys whose names start with a reserved prefix, so they can be escaped as `~`-keys.

An importer may also recognize an equivalent spelling in another scheme and rewrite it to the canonical element. For example, an S3 virtual-hosted HTTPS URL with `?versionId=` becomes `s3://bucket/key?id.version=`.

`id.*` on a native scheme is used only for selection the native syntax cannot express. The `s3://` form has no slot for an object version, so the version is written as `id.version`.

**Anchor:** `unipath://<uuid>.<index-host>[/path]`

- A reference to an entity in the index, not an encapsulation element, so it has no `type+` prefix.
- It replaces everything before it in the chain.
- The path is interpreted by the entity's type: a name for an ns, empty for a dat.
- The host must be a DNS name, and the UUID is lowercase and hyphenated.
- A terminal anchor is valid, but resolving it needs the index.
**Representations:** a JSON/YAML array of element strings; in a shell, each element as a separate quoted argument; or a single string joined with `#`.

## 4. Forms and states

- **Canonical:**
  - `type+driver` is always present for unipath-defined drivers. Native schemes use their own scheme name.
  - Every defaultable selecting filter is written explicitly.
  - Native keys keep their original order. Annotation keys follow them, sorted.
  - An empty path is written `/`.
  - Asserting, hint, and credential filters appear only when supplied.
  - A filter whose default is "none" is omitted.
- **Brief:**
  - Defaulted filters are dropped.
  - `type+` is dropped when the driver has a single output type.
  - An empty path `/` is omitted (`dvdrom:?...`).
  - Native URLs are accepted in the tool's own spelling (`s3://bucket/key`), and the codec converts them.
- **States:** a path is *well-formed* (it parses), *resolved* (index facts filled in), or *canonical* (resolved and normalized). An absolute chain can be made canonical from the registry alone. An anchored chain needs the index. The index stores only canonical paths.
- **Entity identity:** every element prefix of a chain is an entity with a UUID.
  - A derived entity's UUID is a UUIDv5 of its parent's UUID and its own **identity string**. The same path from the same root always gives the same UUID without consulting the index.
  - A physical root has no parent, so its UUID is minted when first seen, and everything below it derives from that.
  - The identity string is a fixed serialization, separate from the display canonical form, so cosmetic changes (escaping, key order, brief-form rules) cannot change UUIDs. The UUIDv5 namespace is a constant frozen in the spec.
  - It contains the driver name, the normalized locator (path plus native query keys), and the selecting `id.` filters. It excludes `is.`, `hint.`, and `cred.`, which describe or reference an entity rather than identify it.
  - For an alternate-key family it contains only the family's declared primary key (section 7), not every known key, so an unresolved path and its resolved form derive the same UUID. If the primary key is not yet known, the entity cannot be derived until resolved: a program reports that, and does not leave the key out.
  - A UUID is computed once at insertion and stored, never recomputed.
- Defaults are static. Canonical form contains only bound values, with no symbolic ones such as `latest`.

## 5. Filters: four classes by prefix

| Class | Prefix | Role | Effect on equality |
|---|---|---|---|
| Selecting | `id.` | changes which object the path picks | decides *same* or *different* |
| Asserting | `is.` | properties that corroborate or contradict | raises confidence or yields *conflict* |
| Hint | `hint.` | embedded identifiers, evidence about identity | corroborates |
| Credential reference | `cred.` | access references, never secrets | ignored |

A key without a reserved prefix is not a filter. It is a native key and part of the locator (section 3).

Unknown keys degrade safely:

- An unprefixed key is native, and therefore selecting.
- An unrecognized `id.` key is selecting.
- An unrecognized `is.` key is asserting.

An unknown key can therefore make two paths *different*, but never falsely *same*. `user.` and `extra.` prefixes do not exist.

### Selecting (`id.`)

A filter selects only if it changes which object is chosen **and** the namespace's native path syntax cannot express it.

- Device selector keys, per driver: `id.guid`, `id.index`, `id.uuid`, and so on.
- `id.session`: the optical recording session (each session has its own volume).
- `id.version`: for example an S3 object version.
- `id.occurrence`: for duplicate archive members (tar, zip). The default is `last`, as with a plain GNU tar extract.
Device selector keys that name the same object form an **alternate-key family** declared in the registry (gpt: guid, index; lvm: uuid, name). Any shared key that matches means *same*. Shared keys that disagree mean *conflict*. No shared key means *unknown* until resolved. A resolved canonical path carries every known key of the family.

Reserved for a later revision: `id.state` and `id.time`. Pins are not part of the path, and pinning is the index's job.

### Asserting (`is.`)

- `is.hash`, `is.size`, `is.mtime`, `is.ctime`, `is.inode`
- `is.variant`: the version or kind of a format, a word that the format's reader defines and that anybody can read off the bytes again, such as `protocol-4` for a pickle. It stands on the element that names the format
- Namespace facts: `is.case`, `is.encoding`, `is.view` (Joliet, Rock Ridge, 8.3 aliases), `is.ptype`
- Timestamps are the driver's native value, an integer by default. The driver interprets it, and a string is used only when the driver's native form is a string.
**`is.hash=algo:length:offset:value,...`**

- Canonical form always writes four fields, and an empty field means the default (length to the end of the stream, offset 0). A value like `0` is never written for a default.
- Brief form is `algo:value`, valid only for algorithms whose digests contain no colon.
- Entries are sorted by algorithm. Each (algorithm, length, offset) appears once.
- The meaning of a bare hash is defined by the driver and frozen once released. For `dat` it is the whole stream.
- An explicit range is counted in bytes from byte 0 of the element's output.
- A bare `dat:` describes the stream leaving the previous element. Hashes may also appear on `dev` and `ns` elements, with driver-defined meaning.


### Hints (`hint.`)

Embedded identifiers that are evidence, not identity, because clones copy them: `hint.serial`, `hint.model`, `hint.disc_id`, `hint.volume_id`, `hint.fs_uuid`, `hint.etag`, `hint.region`, `hint.backing` (the backing file reference in a layered disk image such as qcow2).

A layered image's backing file is not selected through unipath. The driver reads the overlay in place and follows the embedded reference itself, and a missing backing file is the driver's error to report, not something unipath repairs.

**Hints of a search.** A program that finds a format inside of unknown bytes writes a chain that ends with `dat+slice` for the place and `ns+FORMAT` or `dat+FORMAT` for what it found. How it came to that goes into hints on the last element:

| Key | Value | Written when |
|---|---|---|
| `hint.by` | what decided it, 1 to 8 words with commas between them, such as `end-record` | the search gives its reasons |
| `hint.end` | `claimed` (a header says where the format ends), `open` (nobody knows) or `cut` (there are more bytes than are here) | the end was not found and checked |
| `hint.also` | other formats that fit as well, at most 8 names, sorted, with commas between them | there are any |
| `hint.name` | the format that the file name suggests | the contents say something else |

- A word has 1 to 32 characters from `a` to `z`, `0` to `9`, `-` and `.`, and the name of a format also `_`. It is never text from the data that was searched.
- **`is.` or `hint.`?** If anybody can check it again from the bytes, and a mismatch would mean another object, it is `is.`. What is about the search itself is `hint.`, and a wrong guess there never makes a path unusable.
- Like all of these keys, they are not in the identity string: a finding has the same UUID with and without its reasons. A changed `length` in the slice does change it, since that chooses the bytes.

    file:///disk.img#dat+slice:/?length=348&offset=1000#ns+zip:/?hint.by=end-record,directory
    file:///blob.bin#dat+slice:/?length=725&offset=100#ns+pickle:/?hint.by=opcode-walk&is.variant=protocol-4
    file:///blob.bin#dat+slice:/?length=88&offset=4096#ns+safetensors:/?hint.by=header&hint.end=claimed

### Credential references (`cred.`)

Examples: `cred.keyid`, `cred.profile`, `cred.ref`, `cred.user`.

- References only, never secret material.
- The prefix marks a reference to a credential entry. It is not a redaction marker: unipath redacts nothing.
- Whether to store them is the user's decision.

Secrets are out of scope. The user is responsible for being prudent with them, including any secret that appears in a native locator (an HTTPS `token=`, a presigned-URL signature). The `cred.` namespace exists only to reference a credential entry.

## 6. Comparison

Path equality starts without filters: it compares the chain of drivers, the locators (paths and native keys, normalized by the codec), and the `id.*` filters. Asserting filters and hints then adjust confidence. The outcomes are:

- **different**
- **same**
- **corroborated** (asserting filters agree)
- **conflict** (asserting filters disagree, which usually means the content changed)
- **unknown** (non-canonical, so it cannot be decided until resolved)

## 7. Registry

Each driver declares:

- input and output types
- filter defaults, which are static
- alternate-key families, each with a primary key (the most stable one, for example gpt `guid` over `index`, lvm `uuid` over `name`) used for UUID derivation
- hash scope, frozen once released
- native timestamp encoding
- notes on native name syntax
- for a native scheme: its codec (spelling conversion, locator normalization, credential extraction)
The registry is versioned. Stored paths are always canonical, so a changed default cannot alter their meaning.

**Implementation note:** the registry still has to be populated. Each dev and ns driver needs its hash scope, alternate-key families (with primary keys), and native timestamp encoding. Each native scheme needs a codec, starting with `s3`, `https`, `ftp`, `smb`, and `file`.

## 8. Examples

### NVMe, GPT, ext4, zip inside

Canonical:

```text
dev+nvme:/?hint.model=Samsung%20SSD%20980&hint.serial=S64DNX0T123456
#dev+gpt:/?id.guid=5e2a9a6c-1f08-4b7d-8c41-0d52aa77f19b&id.index=2
#ns+ext4:/home/me/a.zip?is.inode=1310725&is.mtime=1764323998
#ns+zip:/docs/b.txt?id.occurrence=last
#dat:/?is.hash=md5:::<hex>,sha256:::<hex>&is.size=9120
```

Brief:

```text
nvme:?hint.model=Samsung%20SSD%20980&hint.serial=S64DNX0T123456#gpt:?id.guid=5e2a9a6c-1f08-4b7d-8c41-0d52aa77f19b&id.index=2#ext4:/home/me/a.zip?is.inode=1310725&is.mtime=1764323998#zip:/docs/b.txt#dat:?is.hash=md5:<hex>,sha256:<hex>&is.size=9120
```

### DVD, ISO9660, zip inside

Canonical:

```text
dev+dvdrom:/?hint.disc_id=<id>&hint.volume_id=BACKUP_2019&id.session=1
#ns+iso9660:/archives/a.zip?is.view=joliet
#ns+zip:/b.txt?id.occurrence=last
#dat:/?is.hash=crc32:::1a2b3c4d&is.size=9120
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
s3://bucket-x/logs/a.gz?hint.etag=%22<md5>%22&hint.region=eu-west-2&id.version=3HL4kqtJlcpXroDTDmJ&is.mtime=1764323998&is.size=48211
#dat+gzip:/
#ns+tar:/var/log/syslog?id.occurrence=last
#dat:/?is.hash=sha256:::<hex>&is.size=9120
```

Brief:

```text
s3://bucket-x/logs/a.gz?id.version=3HL4kqtJlcpXroDTDmJ#gzip:#tar:/var/log/syslog#dat:?is.hash=sha256:<hex>
```

An S3 key containing `?` (AWS CLI spelling `s3://bucket-x/odd?name.txt`) is written with `%3F`:

```text
s3://bucket-x/odd%3Fname.txt
```

### HTTPS with its own query

The native keys `file` and `rev` stay first, in their original order. The native key `id.token` is escaped. Annotations follow, sorted.

```text
https://host.example.com/dl?file=a.zip&rev=7&~id.token=abc&is.size=48211
#ns+zip:/b.txt?id.occurrence=last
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

## Potential future features

- **Dynamic defaults:** symbolic values (`last`, `latest`) in canonical form. Comparing a symbolic value with a bound one would give *unknown* until resolved. Not supported for now.
- **Tape driver:** `dev` to `ns`, with file marks as the namespace keys and the usual implicit select to `dat`, so no model change is expected. Check whether duplicate or overwritten files can reuse `id.occurrence`.

## The manual

[docs/manual](docs/manual/README.md) is a book about unipaths. `./do docs` builds it into `outputs/manual`. It needs Docker or Podman, and the program
[docpub](https://github.com/third-party-dev/docpub) in the `PATH` or in the variable `DOCPUB`; if that's missing, the command says how to get it. No other repository is needed.

## Releasing

One workflow, [.github/workflows/build-release.yml](.github/workflows/build-release.yml), builds the Go binaries ([golang/](golang/README.md)) and the Python wheel and sdist ([python/](python/README.md)).

| Push to | What happens |
|---|---|
| `main` | nothing |
| `publish` | builds and tests everything and uploads the files as workflow artifacts (kept 30 days). No release. |
| a tag starting with `v` (for example `v0.2.0`) | the same, then creates the GitHub release for that tag, with the Go binaries, the wheel, the sdist and `SHA256SUMS` attached. A name containing a hyphen (`v0.2.0-rc1`) is marked as a pre-release. |
| a branch starting with `v` (for example `v0.2.0`) | the same, then creates the GitHub release and the tag `v0.2.0` at that commit, with the Go binaries, the wheel, the sdist and `SHA256SUMS` attached. A name containing a hyphen (`v0.2.0-rc1`) is marked as a pre-release. |

What is built and checked:

- **Go:** `go vet` and `go test`, a compile-only check for other architectures, x64 binaries (`unipath-linux-glibc-amd64`, `unipath-linux-musl-amd64`, `unipath-windows-amd64.exe`), and a smoke test of the Linux binary in a glibc and a musl container.
- **Python:** the unit tests on Python 3.9 to 3.14, a differential test against the freshly built Go binary, a pure-Python wheel (`py3-none-any`) and an sdist, `twine check`, and an install of the wheel into a clean Python 3.9 environment. A Windows job runs the Windows prober for the first time on real Windows; it is `continue-on-error`, so read its log but it does not block a release.

Version rule: the tag or branch name must be `v<version>`, and all three implementations must carry that version, or the build fails before anything is built ([.github/scripts/check-version.sh](.github/scripts/check-version.sh)):

| File | Spelling for `v0.2.0-rc1` |
|---|---|
| [golang/cmd/unipath/VERSION](golang/cmd/unipath/VERSION) | `0.2.0-rc1` |
| [python/src/thirdparty/unipath/_version.py](python/src/thirdparty/unipath/_version.py) | `0.2.0rc1` (PEP 440 has no hyphen) |
| [rust/Cargo.toml](rust/Cargo.toml) (and `Cargo.lock`, which `cargo` writes) | `0.2.0-rc1` |

Release steps:

```sh
# 1. Set the three versions and commit.
echo 0.2.0 > golang/cmd/unipath/VERSION
sed -i 's/^__version__ = .*/__version__ = "0.2.0"/' python/src/thirdparty/unipath/_version.py
sed -i '0,/^version = .*/s//version = "0.2.0"/' rust/Cargo.toml && (cd rust && cargo update --offline --workspace)
git commit -am "Release 0.2.0"

# 2. (Optional) dry run: build everything without releasing, then download the artifacts from the Actions run.
git push origin main:publish

# 3. Tag the release and push the tag. This builds, tests and publishes the release.
git tag v0.2.0
git push origin v0.2.0

# Keep main in step with what was released.
git push origin main
```

Notes:

- Releasing from a tag is the recommended way. Pushing a branch `v0.2.0` instead (`git push origin main:v0.2.0`) also works: the release job then creates the tag itself, so do not create the tag yourself in that case. The branch and the tag then share a name, so use `refs/tags/v0.2.0` (or `git checkout --detach v0.2.0`) when you mean the tag, and consider deleting the branch afterwards (`git push origin :v0.2.0`; the tag stays).
- A release is created once per name. To redo one, delete the GitHub release, the tag and any branch of that name, fix, and push again. Prefer a new patch version once anyone may have downloaded it.
- `git push origin main:publish` is a fast-forward as long as `main` only moves forward; if `publish` has diverged, add `--force` (only `publish`, never a release branch you have released from).
- The Python distribution is only attached to the GitHub release. Nothing is uploaded to PyPI.
- The Python tests run on `ubuntu-24.04` rather than `ubuntu-latest` so every supported Python stays available.

## Draft pparse selectors

The proposed pparse selectors are described in [PPARSE-DRAFT.md](PPARSE-DRAFT.md).
