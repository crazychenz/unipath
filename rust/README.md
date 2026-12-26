# unipath (Rust)

A `no_std` + `alloc` crate with no dependencies: the unipath model, a parser and a
formatter for canonical and brief form (see the [grammar](../README.md)). Decoded names,
authorities, keys and values are bytes, since a path need not be UTF-8. Errors are plain
codes (`ErrorKind`), not strings.

- `parse_element`, `parse_elements`, `parse_chain`: read canonical or brief strings. The
  `Registry` supplies driver types for brief spellings (`Registry::standard()` matches the Go
  tool; `Registry::empty()` knows nothing).
- `render_element`, `Chain::render`, `Chain::to_strings`: write `Form::Canonical` or `Form::Brief`.
- `hash`: `is.hash` entries and their brief/expanded forms. `encode`: the percent-encoding sets.

Not here yet: chain validation, entity identity (UUIDv5), comparison.

## Tests

```sh
cargo test        # in this directory
```

`../testdata/corpus.json` is shared with the Go tool: its expected strings were written by the
Go renderer (`golang/internal/grammar/corpus_test.go`, `UNIPATH_WRITE_CORPUS=1` regenerates
them), and the Rust test must render the same canonical and brief strings and parse them back.
