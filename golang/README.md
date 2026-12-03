# unipath (Go implementation)

The Go implementation of the `unipath` command-line tool for the grammar in [../README.md](../README.md). Everything Go-specific lives in this folder: sources, build scripts, the Dockerfile, and docs. Usage: [docs/unipath.md](docs/unipath.md). Plan and implementation notes: [docs/plans/PLAN-unipath.md](docs/plans/PLAN-unipath.md).

All commands below are run from this `golang/` folder unless they say otherwise.

```sh
scripts/build.sh test       # vet and test, in the pinned golang container
scripts/build.sh release    # x64 binaries into dist/
scripts/build.sh all        # test, release, cross-compile check, smoke test
```

## Docker image

A [Dockerfile](Dockerfile) builds a minimal image (about 4 MB: `FROM scratch` plus the static binary). It is a local build only: the release workflow does not publish an image.

```sh
scripts/build.sh image                 # builds unipath:<version>
# or directly:
docker build --build-arg VERSION=0.1.1 -t unipath .
```

`scripts/build.sh image` tags the image with the version it computes (see "Version locations" below). Docker tags cannot contain `+`, so a development build `0.1.1+abc1234` is tagged `unipath:0.1.1-abc1234`. The `VERSION` build argument is optional: without it the version embedded from `cmd/unipath/VERSION` is used. The Go toolchain image is the `GO_IMAGE` build argument (default `golang:1.26-bookworm`, the same one `scripts/dgo` uses).

`unipath resolve` describes the system it runs on, so inside a container it sees the container's mounts. Mount the path you want resolved, and for the device identity also mount the host's sysfs and udev data (read-only):

```sh
docker run --rm \
  -v "$PWD:/data:ro" \
  -v /sys:/sys:ro -v /run/udev:/run/udev:ro \
  unipath resolve /data/README.md
```

The result is the same chain as running the binary on the host, because a bind mount keeps the source device's major and minor number. Without the two extra mounts the chain is still produced, but the partition GUID and similar details are missing and it is marked partial, with a warning on stderr. Reading a partition table directly from the disk additionally needs `--device /dev/<disk>` (and permission to read it). The image has no shell and no other tools.

## Releasing the tool

The Go binaries are built and released together with the Python wheel by one GitHub Actions workflow, [../.github/workflows/build-release.yml](../.github/workflows/build-release.yml). Release steps, triggers and version rules are in [../README.md](../README.md#releasing).

The Go-specific part: [cmd/unipath/VERSION](cmd/unipath/VERSION) holds the version (one line, no leading `v`, for example `0.1.1`). It is embedded in the binary and printed by `unipath --version`. A binary built from anywhere other than the commit tagged `v<version>`, or from a dirty tree, reports `<version>+<short sha>` (plus `.dirty`), so a development build cannot be mistaken for a release. The workflow tags its checkout of a release branch locally (a release tag is already there) before building, so release binaries report the plain version.

`scripts/build.sh test` and `scripts/build.sh all` run the same checks locally that the workflow runs.
