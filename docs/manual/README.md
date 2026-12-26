# The unipath manual

A book about unipaths: why they exist, the notation, its design, the command, the Python package, pparse, recipes, and a
part for developers. It's written for somebody who can program a little and knows nothing about block devices.

## What's here

| Path | What |
| --- | --- |
| `manifest.yml` | the order of the chapters |
| `chapters/` | the chapters. A folder with the name of a chapter has its example scripts |
| `chapters/computer/make_files.py` | writes the made-up computer that all the examples use |
| `diagrams/` | the pictures, and `scripts/draw.py`, which draws them |

## Building it

The build pipeline and the page design live in the yannt repository, and the pipeline runs in Docker. From `docs/pipeline` there:

```sh
./build.sh --manual unipath=../../../unipath/docs/manual --manifest unipath --targets web,epub,pdf
```

`--manual unipath=DIR` says where this folder is, relative to where you are, and `--manifest unipath` says to build it as a
book of its own. The result is in `out/`.

The same option puts chapters of this manual into another book. The combined yannt volume does that: its manifest has an
entry `{manual: unipath, parts: [...]}`, and it's built with `./build.sh bible` in `docs/manual-next` of that repository.
A new chapter has to be named there too, under `parts` or under `skip`. Otherwise the build stops and says so.

## Checking the examples

Every command in the text has been run, and its output is what came out. To run them again, with yannt beside this repository:

```sh
python3 ../../../yannt/docs/manual-next/tools/check_examples.py chapters/*.md
```

`--fill` writes the output into code blocks that have a command and nothing else. The examples need no root rights and no
real devices. Some use `pparse` and `yannt`, `dev-testing.md` needs the Go program in `golang/dist`, and `dev-facts.md` needs `sfdisk`.
