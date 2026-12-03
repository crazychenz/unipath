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
docker build --build-arg VERSION=0.1.0 -t unipath .
```

`scripts/build.sh image` tags the image with the version it computes (see "Version locations" below). Docker tags cannot contain `+`, so a development build `0.1.0+abc1234` is tagged `unipath:0.1.0-abc1234`. The `VERSION` build argument is optional: without it the version embedded from `cmd/unipath/VERSION` is used. The Go toolchain image is the `GO_IMAGE` build argument (default `golang:1.26-bookworm`, the same one `scripts/dgo` uses).

`unipath resolve` describes the system it runs on, so inside a container it sees the container's mounts. Mount the path you want resolved, and for the device identity also mount the host's sysfs and udev data (read-only):

```sh
docker run --rm \
  -v "$PWD:/data:ro" \
  -v /sys:/sys:ro -v /run/udev:/run/udev:ro \
  unipath resolve /data/README.md
```

The result is the same chain as running the binary on the host, because a bind mount keeps the source device's major and minor number. Without the two extra mounts the chain is still produced, but the partition GUID and similar details are missing and it is marked partial, with a warning on stderr. Reading a partition table directly from the disk additionally needs `--device /dev/<disk>` (and permission to read it). The image has no shell and no other tools.

## Releasing the tool

The `unipath` command is built and released by GitHub Actions ([../.github/workflows/golang-build.yml](../.github/workflows/golang-build.yml)).

- A push to `main` does nothing.
- A push to the `publish` branch builds (vet, test, compile-only checks for other architectures, x64 release binaries, a glibc and a musl smoke test) and uploads the binaries as a workflow artifact. No release is created.
- A tag starting with `v` does the same build and then creates a GitHub release with the binaries and a `SHA256SUMS` file. A tag containing a hyphen (`v0.2.0-rc1`) is marked as a pre-release.

The workflow runs the same `scripts/build.sh` as a local build, inside the pinned `golang` container.

### Version locations

| Where | What |
|---|---|
| [cmd/unipath/VERSION](cmd/unipath/VERSION) | the version, one line, no leading `v` (for example `0.1.0`). This is the only file to edit. It is embedded in the binary and printed by `unipath --version`. |
| git tag `v<version>` | must equal `v` plus the contents of `VERSION`. The workflow fails the tag build if they differ. |

A binary built from anywhere other than the commit tagged `v<version>`, or from a dirty tree, reports `<version>+<short sha>` (plus `.dirty`), so a development build cannot be mistaken for a release.

### Release steps

Run these from the repository root (the workflow lives there and the tag applies to the whole repository).

```sh
# 1. Set the new version and commit it.
echo 0.2.0 > golang/cmd/unipath/VERSION
git commit -am "Release 0.2.0"

# 2. (Optional) Dry run: build everything without releasing, and download the artifact from the Actions run.
git push origin main:publish

# 3. Tag the commit and push the tag. This builds and publishes the release.
git tag -a v0.2.0 -m "unipath 0.2.0"
git push origin v0.2.0

# Keep main in step with what was released.
git push origin main
```

Notes:

- `golang/scripts/build.sh test` and `golang/scripts/build.sh all` run the same checks locally before pushing anything.
- `git push origin main:publish` is a fast-forward as long as `main` only moves forward. If `publish` has diverged, add `--force` (only `publish`, never a release tag).
- A release is created once per tag. To redo one, delete the GitHub release and the tag (`git push origin :refs/tags/v0.2.0`, `git tag -d v0.2.0`), fix, and tag again. Prefer a new patch version once anyone may have downloaded it.
- To publish a pre-release, put the suffix in `VERSION` too (`0.2.0-rc1`) and tag `v0.2.0-rc1`.
- The workflow is Go-specific (`.github/workflows/golang-build.yml`) but its `v*` tag trigger applies repository-wide. If another implementation later needs its own release tags, give each its own tag prefix and change the trigger filters.
