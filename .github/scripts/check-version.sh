#!/usr/bin/env bash
# Release guard: the branch name must be v<version>, where <version> is the version of ALL
# implementations (one repository release carries the Go binaries, the Python wheel and the Rust crate's source).
#
#   golang/cmd/unipath/VERSION                      0.2.0-rc1   (Go / SemVer spelling)
#   python/src/thirdparty/unipath/_version.py       0.2.0rc1    (PEP 440 spelling: no hyphen)
#   rust/Cargo.toml                                 0.2.0-rc1   (SemVer spelling)
#
# Usage: check-version.sh <branch-name>
set -euo pipefail
cd "$(dirname "$0")/../.."
name="${1:?usage: check-version.sh <branch-name>}"
go_version="$(tr -d '[:space:]' < golang/cmd/unipath/VERSION)"
py_version="$(sed -n 's/^__version__ = "\(.*\)"$/\1/p' python/src/thirdparty/unipath/_version.py)"
rust_version="$(sed -n 's/^version = "\(.*\)"$/\1/p' rust/Cargo.toml | head -n 1)"
want_py="${go_version//-/}"
status=0
if [ "$name" != "v$go_version" ]; then
  echo "::error::branch $name does not match golang/cmd/unipath/VERSION (expected v$go_version)"
  status=1
fi
if [ "$py_version" != "$want_py" ]; then
  echo "::error::python/src/thirdparty/unipath/_version.py says '$py_version' but the Go VERSION '$go_version' needs '$want_py'"
  status=1
fi
if [ "$rust_version" != "$go_version" ]; then
  echo "::error::rust/Cargo.toml says '$rust_version' but the Go VERSION says '$go_version'"
  status=1
fi
[ "$status" -eq 0 ] && echo "version ok: $name (go $go_version, python $py_version, rust $rust_version)"
exit "$status"
