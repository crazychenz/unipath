#!/bin/sh
# tools/docpub.sh ARGUMENT ...: runs docpub, which makes the manual. docpub is a tool of the environment and not of this package:
# it's the program in $DOCPUB, or `docpub` in the PATH.
#
# Each package with a manual has a copy of this file.
set -eu
program=${DOCPUB:-docpub}
if ! command -v "$program" >/dev/null; then
  if [ -n "${DOCPUB:-}" ]; then
    echo "error: DOCPUB is $DOCPUB, and that's no program" >&2
  else
    echo "error: docpub is missing. It makes the manual; nothing else here needs it." >&2
  fi
  cat >&2 <<'HELP'
Get it once, for all packages:
  git clone git@github.com:third-party-dev/docpub.git
  docpub/do install        # links docpub into ~/.local/bin
Or say where it is: DOCPUB=/path/to/docpub/bin/docpub ./do docs
It also needs Docker or Podman.
HELP
  exit 127
fi
exec "$program" "$@"
