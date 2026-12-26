# A map of unipath's code

For 130 years, a kilogram was a thing: a cylinder of metal in a vault near Paris. Copies were made, and countries took them home. Every few decades some of the copies came back and were compared with the original. Around 1990 the numbers didn't agree any more. Over a century, original and copies had drifted apart by some fifty millionths of a gram.

Which one had changed? There was no way to tell. The one in the vault was the kilogram by definition, so by definition it was the others. Since 2019, a kilogram is no longer a thing. It's defined by a constant of nature, which anybody can check who has the equipment.

unipath exists three times: in Go, in Python and in Rust. Sooner or later two of them will disagree. It helps to know beforehand which one is right.

> **The question.** What's where, what's missing where, and who decides when two programs don't agree?

## The repository

```text
README.md        the grammar: what a unipath is and means
PPARSE-DRAFT.md  a proposal: byte ranges, nodes, references
testdata/        examples that all programs must agree on
golang/          the command as one file without dependencies
python/          the library, and the same command
rust/            the notation only, for use in other programs
docs/notes/      research, and a list of all differences
docs/manual/     the unipath manual
```

The answer to the question is the first line. The grammar decides, and not a program. If a program does something else, the program is wrong, or the grammar is, and then it's the grammar that has to be changed first. The examples in `testdata` turn as much of it as possible into something that a test can check.

## Three programs

They aren't three copies of the same thing:

| | Go | Python | Rust |
| --- | --- | --- | --- |
| made for | a computer that you may not install anything on | your own programs | being built into others, even without an operating system |
| writes unipaths | yes | yes | yes |
| reads them | no | yes | yes |
| checks chains | no | yes | no |
| `unipath resolve` | yes | yes | no |
| rules for `slice` and `pparse` steps | yes | yes | yes |
| depends on | nothing at run time | nothing but Python, 3.9 or later | nothing |

If you've found a disk in an old computer and want to know what's on it, you want the Go program: copy one file there, and run it. If you're writing a tool, you want the Python package. The Rust crate makes no use of files at all, and it works with bytes instead of text. We'll see why in the chapter on names.

## The Python package

```text
model.py       Element, Chain, Anchor: the objects. Never changed once made
build.py       dev(), ns(), dat(), native(): short ways to make them
parse.py       text to objects
render.py      objects to text
encode.py      percent signs: which characters may stay as they are
registry.py    the drivers: types, default keys, alternate keys, dates
validate.py    may this step follow that one?
selectors.py   the rules for slice and pparse steps, and references
hashing.py     checksums, and how is.hash is written
partition/     gpt.py and mbr.py read partition tables
resolve/       from a path to a chain, one module per system
cli/           the command
index/         reserved. Importing it is an error, on purpose
```

Read it in that order. `model.py` is the center, and everything else either makes these objects or looks at them. You can also draw a line through the list, after `hashing.py`. Nothing above that line touches the computer it runs on.

`resolve/` has the same line in small. `linux.py`, `stack.py` and `mountinfo.py` decide, and `sysfs.py` fetches. For Windows, `windows.py` decides and `windows_api.py` fetches. That's how the logic for Windows can be tested on Linux.

## The registry

Many questions that look like code are answered by a table. May XFS follow a partition? How does NTFS count time? Which key of a logical volume is the reliable one? Look in `registry.py`, `registry.go` or `registry.rs`, and expect to find a line for each driver.

The three tables are three files, and nothing keeps them in step automatically. If you add a driver, add it to all of them, and add an example to `testdata`. That's when a test will notice if you forgot one.

## Where to go with what

| You want to | Open |
| --- | --- |
| add a driver | the three registries, then `testdata/` |
| fix a wrong device or partition | `resolve/stack.py`, and its twin `stack.go` |
| know what a disk said | `partition/`, then the udev files that `resolve/sysfs.py` reads |
| fix a badly written name | `encode.py`, and check the grammar first |
| know why a chain is refused | `parse.py` if it can't be read, `validate.py` if it makes no sense |
| support another system | a new module in `resolve/`, beside `stub.py` |
| know why Go and Python differ | `docs/notes/golang-v-python.md` lists every difference that's intended |

## Loose boards

A few places where a visitor may stumble:

- **The registry knows few archives.** `ns+zip`, `ns+tar` and `dat+gzip` are read and written, but nobody checks where they stand, and the brief form can't leave out the type. All default keys in the grammar's examples depend on such drivers. So at present, `canonicalize()` has nothing to add for any built-in driver.
- **`identity_fields` is the beginning of the UUIDs**, and nothing uses it yet. If it only finds a key that isn't the reliable one, it leaves it out without a word. Partition 1 and partition 2 of a disk then have equal fields, if the partition IDs aren't known. The grammar says that there should be no answer in this case. Fix this before you build something on it.
- **The word "partial"** is printed with the reason "does not start at a root". That's one reason of several. A chain can also have a hole in the middle.
- **`scripts/dgo` shows the container only the folder `golang`.** The tests with the shared examples need `testdata` beside it, and fail there. With the whole repository in the container, they pass.

> **Rule.** When programs disagree, ask the text that all of them are written from. If it has no answer, that's what has to be fixed first.

## Summary

The grammar is in the README, and it has the last word. `testdata` has the examples. Go is for taking along, Python for building on, Rust for building in. In each, one group of files deals with the notation and another with the computer.

## Try it

1. A new file system, `zfs`, should be known to `resolve`. How many places do you have to change? *(In Python, the list of file systems and the table from Linux names to drivers; the same in Go; the Rust registry; and an example. ZFS also spreads over several disks, so expect a partial chain.)*
2. Find the line in `render.py` that decides whether `dev+` may be left out. Whom does it ask?
3. Why does importing `thirdparty.unipath.index` fail on purpose? *(So that nobody can build on something that doesn't exist yet and get a silent surprise later.)*
