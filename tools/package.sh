#!/bin/sh
# tools/package.sh: what is given away of unipath, in dist/ (or in DIST): the programs in Go (needs docker or podman), the wheel, the source
# distribution, and the manual (tools/package-manual.sh; MANUAL=no leaves it out). The workflow in .github does the same for a release on GitHub.
# RELEASE=1: the programs say the plain version before there is a tag, if nothing in golang/ was changed.
set -eu
cd "$(dirname "$0")/.."
DIST=${DIST:-$PWD/dist}
mkdir -p "$DIST"
DIST=$(cd "$DIST" && pwd)
version=$(cat golang/cmd/unipath/VERSION)
golang/scripts/build.sh release
for f in linux-glibc-amd64 linux-musl-amd64 windows-amd64.exe; do cp -f "golang/dist/unipath-$f" "$DIST/unipath-$version-$f"; done
# From a copy, as setuptools leaves its folders where it builds.
rm -rf outputs/wheel
mkdir -p outputs/wheel
cp -R python outputs/wheel/
python3 -m pip wheel --quiet --no-deps --no-build-isolation --wheel-dir "$DIST" outputs/wheel/python
(cd outputs/wheel/python && python3 -c 'import sys; from setuptools import build_meta; build_meta.build_sdist(sys.argv[1])' "$DIST" >/dev/null)
rm -rf outputs/wheel
ls "$DIST"/unipath-"$version"* "$DIST"/thirdparty_unipath-"$version"*
./tools/package-manual.sh unipath "$version" "$DIST"
