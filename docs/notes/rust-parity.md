# Rust Unipath parity

The [grammar](../../README.md) and the [Go and Python behavior
matrix](golang-v-python.md) are the reference. Rules shared by the existing
implementations apply to Rust as well. Preserve the dependency-free
`no_std` grammar for library callers. Host probing and the command line are
opt-in Rust features.

| Shipped behavior | Rust work | Beads |
|---|---|---|
| Canonical and brief strings, raw bytes, selectors and anchors | Keep the shared corpus and extend it for uncovered cases | yannt-yrab.2 |
| Python builders, validation and driver registration | Expose Rust constructors, explicit validation and registration without loading Python code | yannt-yrab.2 |
| Resolve to a chain with metadata, diagnostics and partial results | Provide an in-process API returning a byte-preserving chain | yannt-yrab.3 |
| Linux mount selection, bind roots, NFS and SMB | Use mountinfo and native path operations, with a synthetic sysroot for tests | yannt-yrab.4 |
| GPT and MBR partition identifiers | Use bounded, read-only disk probing | yannt-yrab.5 |
| Linux device chains, loop backing, LVM and MD | Read sysfs and udev in process, retain the established depth limits and partial chains | yannt-yrab.6 |
| File metadata and five supported digests | Read the same file for metadata and hashing, with read limits and change checks | yannt-yrab.7 |
| Windows local volumes and network paths | Use native handles and device APIs | yannt-yrab.8 |
| Resolve flags, text, JSON, diagnostic routing and exit status | Provide a Rust CLI that calls the library | yannt-yrab.9 |
| Shared functional vectors and platform checks | Check all three implementations against the shared contract | yannt-yrab.10 |

Rust should honor the existing exit codes and output fields. Layout of help
text and host-specific errors can vary, as they do between Go and Python.
Use the shared name and annotation ordering for rendered paths. Keep Unicode
replacement in diagnostic JSON separate from byte-preserving paths.

The Python index command is a stub. Entity UUID derivation, comparison and
anchored resolution are future features in both existing implementations.
Python entry point discovery is Python-specific. Rust callers can register
drivers directly.
