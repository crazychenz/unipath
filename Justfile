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
