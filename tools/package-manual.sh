#!/bin/sh
# tools/package-manual.sh NAME VERSION DIST: the manual of this package for giving away, as DIST/NAME-manual-VERSION.pdf, .epub and
# -web.tar.gz. It is built first (./do docs), which needs docpub; without that, or with MANUAL=no, there is none, and it says so.
#
# Each package with a manual has a copy of this file.
set -eu
cd "$(dirname "$0")/.."
name=$1-manual-$2 dist=$3
[ "${MANUAL:-}" != no ] || { echo "SKIPPED: the manual (MANUAL=no)"; exit 0; }
command -v "${DOCPUB:-docpub}" >/dev/null || { echo "SKIPPED: the manual (docpub isn't here: tools/docpub.sh says how to get it)"; exit 0; }
TARGETS=pdf,web,epub ./do docs
cp -f outputs/manual/book.pdf "$dist/$name.pdf"
cp -f outputs/manual/book.epub "$dist/$name.epub"
tar -czf "$dist/$name-web.tar.gz" --owner=0 --group=0 -C outputs/manual --transform "s,^web,$name," web
ls "$dist/$name".pdf "$dist/$name".epub "$dist/$name"-web.tar.gz
