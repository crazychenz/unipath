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

The [yannt workspace](https://github.com/third-party-dev/yannt-ws) builds it, with docpub, in Docker or podman. The page design is
pparse's, so all three have to be beside each other in `packages/`, as they are there. In the top folder of the workspace:

```sh
packages/docpub/bin/docpub build --project-root packages --manifest unipath/docs/manual/manifest.yml --targets web,epub,pdf --out outputs/unipath
```

Its chapters are also a part of the bible, the volume with all manuals. Its manifest there, `docs/bible.yml`, has an
entry `{manual: unipath, parts: [...]}`, and it's built with `./do docs`.
A new chapter has to be named there too, under `parts` or under `skip`. Otherwise the build stops and says so.

## Checking the examples

Every command in the text has been run, and its output is what came out. To run them again, in the top folder of the workspace:

```sh
python3 docs/tools/check_examples.py packages/unipath/docs/manual/chapters/*.md
```

`--fill` writes the output into code blocks that have a command and nothing else. The examples need no root rights and no
real devices. Some use `pparse` and `yannt`, `dev-testing.md` needs the Go program in `golang/dist`, and `dev-facts.md` needs `sfdisk`.
