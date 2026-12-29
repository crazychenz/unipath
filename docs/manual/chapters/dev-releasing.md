# Releasing unipath

This chapter is for whoever gives a version of unipath to other people. GitHub does the last part by itself here, so the step that looks smallest, the push of a tag, is the one that counts.

> **The question.** Three programs in three languages have to leave together, under one number. What do you prepare, and what happens when you push?

## A tag is a release

The file `.github/workflows/build-release.yml` tells GitHub what to do after a push:

| You push | GitHub |
| --- | --- |
| `main` | does nothing |
| the branch `publish` | builds and tests everything, and keeps the files for 30 days |
| a tag that begins with `v` | does the same, and then **makes a release**, with the files, that everyone can see who sees the repository |

So don't push a tag to see what happens. Push to `publish` for that.

## The ten steps

**1. Start clean:** on `main`, everything committed.

**2. Raise the version.** Go, Python and Rust each keep it in a file of their own, and the workflow refuses if they disagree. One command sets all:

```text
$ ./do bump-version minor --dry-run
golang/cmd/unipath/VERSION                   0.1.1 -> 0.2.0
python/src/thirdparty/unipath/_version.py    0.1.1 -> 0.2.0
rust/Cargo.toml                              0.1.1 -> 0.2.0
rust/Cargo.lock (unipath)                    0.1.1 -> 0.2.0
Nothing was changed.
```

Without `--dry-run` it changes them. It takes `major`, `minor`, `patch`, or a version. Then look for the old number in this manual: the chapters say which version they describe.

**3. Write down what changed,** in `CHANGELOG.md`, under a heading with the version. A change of the grammar comes first. It decides which paths that people have saved still work.

**4. Commit both.**

**5. Test:** `./do test` for Python and Rust, `./do test-go` for Go, and `./do check-docs` for the commands in this manual.

**6. Make the files:** `RELEASE=1 ./do package` leaves the programs, the wheel, the source distribution and the manual in `dist/`. The variable tells the program in Go to call itself `0.2.0` before there is a tag. Without it, it adds the commit to its name, as [Building unipath](dev-building.md) explains.

**7. Try them** in an empty environment and an empty folder.

**8. Tag the commit:** `git tag -a v0.2.0 -m "unipath 0.2.0"`. The tag is only on your computer so far.

**9. Push** `main`, wait, and look at it once more. Then push the tag: `git push origin v0.2.0`. GitHub builds everything again from the source, and makes the release. The files are its own and not the ones from your `dist/`.

**10. Publish the rest.** The manual isn't among the files of the workflow, so add it to the release by hand if it should be there. Nothing is uploaded to PyPI.

> **Rule.** A tag that begins with `v` is pushed once, and when everything else is done.

If something is wrong, make the next version. Deleting a release takes it from the page, but not from those who have it.

## Summary

Steps 1 to 8 are on your computer, and can be repeated. Step 9 publishes. Between the two, there's the branch `publish`, where GitHub does all of it but the release.
