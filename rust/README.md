# unipath (Rust)

The default crate is `no_std` + `alloc` with no dependencies. It builds,
parses, validates and renders chains in canonical and brief form. Decoded names
and annotations are bytes. See the [grammar](../README.md).

- Use `build` or `Element::new` to make elements, `Registry::register_with_inputs`
  to add a driver, and `Chain::validate` to check a chain explicitly.
- Enable `json` for `parse_json`, which accepts a JSON array of element strings.
- Enable `resolve` for `unipath::resolve::resolve(path, &Options)`. The
  resolver uses Linux mount and device metadata or Windows APIs. It returns
  the chain, whether it is partial, and any diagnostics. Set `no_hash: true`
  to skip reading file contents. No helper command is required.
- Enable `cli` to build the `unipath` command.

From this directory:

```sh
cargo build --locked --features cli
cargo test --locked --all-features
cargo build --locked --target wasm32v1-none
```

The shared corpus checks notation. The Python differential test compares
resolver output and exit status with the current Go and Rust binaries.
See [Rust parity](../docs/notes/rust-parity.md) for the scope.
