# The recipes of unipath: three implementations of one grammar.

default:
    @./do --list

# Go needs docker or podman (golang/scripts/build.sh), Rust needs cargo. Python needs no build.
build: go rust

go:
    golang/scripts/build.sh release

rust:
    cd rust && cargo build --release

# Python and Rust; `./do test-go` for Go.
test:
    cd python && PYTHONPATH=src python3 -m unittest discover -s tests -t .
    cd rust && cargo test

test-go:
    golang/scripts/build.sh test

# The manual (docs/manual), in outputs/manual, with docpub: tools/docpub.sh says where that is looked for. TARGETS=pdf,web,epub,llms chooses formats.
docs:
    tools/docpub.sh build --manifest docs/manual/manifest.yml --out outputs/manual --targets "${TARGETS:-pdf,web,epub}"

# Runs the commands in the manual and compares what they print.
check-docs *chapters:
    docs/manual/check_examples.py {{chapters}}

# The version in every file that has it (tools/versions.txt): major, minor, patch or a version, with --dry-run to only look.
bump-version *args:
    @python3 tools/bump_version.py {{args}}

# What is given away, in dist/ (or DIST): the programs in Go, the wheel, the source distribution, and the manual (MANUAL=no: without it).
package:
    ./tools/package.sh

# What was built and is not in dist/: where it is, how old, and whether its source is newer. Builds nothing; --missing shows the rest, too.
show-built *args:
    @python3 tools/show_built.py {{args}}
