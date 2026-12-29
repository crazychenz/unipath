#!/usr/bin/env bash
# Build, test and cross-check the Go implementation of unipath (run from anywhere; it works in golang/). Everything runs in the pinned Go container (scripts/dgo).
#
#   scripts/build.sh test      go vet + go test on the host architecture
#   scripts/build.sh release   x64 release binaries into dist/
#   scripts/build.sh check     compile-only (build + vet) for other architectures; runs nothing
#   scripts/build.sh smoke     run the linux binary in a glibc and a musl container
#   scripts/build.sh image     build the Docker image unipath:<version> from the Dockerfile
#   scripts/build.sh all       test, release, check, smoke
set -euo pipefail
cd "$(dirname "$0")/.."
dgo=scripts/dgo
# The release version lives in cmd/unipath/VERSION. A build from exactly the commit tagged
# v<version> (and a clean tree) reports it as is; any other build gets a +<sha> suffix so
# it can never be mistaken for the release.
base="$(tr -d '[:space:]' < cmd/unipath/VERSION)"
version="$base"
# RELEASE=1 says that this commit gets the tag once everything is built (../tools/package.sh).
if { [ -z "${RELEASE:-}" ] && ! git describe --exact-match --tags --match "v${base}" HEAD >/dev/null 2>&1; } || [ -n "$(git status --porcelain -- . 2>/dev/null)" ]; then
  version="${base}+$(git rev-parse --short HEAD 2>/dev/null || echo unknown)"
  [ -n "$(git status --porcelain -- . 2>/dev/null)" ] && version="${version}.dirty"
fi
ldflags="-s -w -X main.version=${version}"
glibc_image="${GLIBC_IMAGE:-debian:12}"
musl_image="${MUSL_IMAGE:-alpine:edge}"

# Compile-only targets. These are not run or tested; they catch architecture-width,
# endianness and build-tag mistakes before another architecture is shipped.
check_targets="linux/arm64 linux/riscv64 linux/386 linux/arm linux/ppc64le linux/s390x windows/arm64 windows/386 darwin/arm64 freebsd/amd64"

cmd_test() {
  $dgo go vet ./...
  $dgo go test ./...
}

build_one() { # os arch out
  DGO_ENV="-e GOOS=$1 -e GOARCH=$2" $dgo go build -trimpath -ldflags "$ldflags" -o "$3" ./cmd/unipath
}

cmd_release() {
  mkdir -p dist
  # Pure Go (CGO_ENABLED=0) gives a static binary that runs on glibc and musl alike,
  # so the two Linux names are the same build; `smoke` proves it on both libcs.
  build_one linux amd64 dist/unipath-linux-glibc-amd64
  cp dist/unipath-linux-glibc-amd64 dist/unipath-linux-musl-amd64
  build_one windows amd64 dist/unipath-windows-amd64.exe
  ls -l dist
}

cmd_check() {
  local t os arch
  for t in $check_targets; do
    os="${t%/*}"; arch="${t#*/}"
    echo "== $t"
    DGO_ENV="-e GOOS=$os -e GOARCH=$arch" $dgo go build -o /dev/null ./cmd/unipath
    DGO_ENV="-e GOOS=$os -e GOARCH=$arch" $dgo go vet ./...
  done
  echo "cross-compile check ok: $check_targets"
}

cmd_smoke() {
  local f
  f="$(mktemp)"; printf 'hello' > "$f"
  for pair in "$glibc_image:unipath-linux-glibc-amd64" "$musl_image:unipath-linux-musl-amd64"; do
    local image="${pair%%:unipath*}" bin="unipath-${pair#*:unipath-}"
    echo "== $bin in $image"
    docker run --rm -v "$PWD/dist:/d:ro" -v "$f:/t/hello:ro" "$image" /d/"$bin" --version
    docker run --rm -v "$PWD/dist:/d:ro" -v "$f:/t/hello:ro" "$image" /d/"$bin" resolve --json /t/hello | head -20 || true
  done
  rm -f "$f"
}

cmd_image() {
  # Docker tags cannot contain '+', so 0.1.1+abc1234 becomes unipath:0.1.1-abc1234.
  local tag="${version//+/-}"
  docker build --build-arg "VERSION=${version}" -t "unipath:${tag}" .
  echo "built unipath:${tag}"
}

case "${1:-all}" in
  test) cmd_test ;;
  release) cmd_release ;;
  check) cmd_check ;;
  smoke) cmd_smoke ;;
  image) cmd_image ;;
  all) cmd_test; cmd_release; cmd_check; cmd_smoke ;;
  *) echo "usage: $0 test|release|check|smoke|image|all" >&2; exit 1 ;;
esac
