# The unipath manual

A book about unipaths: why they exist, the notation, its design, the command, the Python package, recipes, and a
part for developers. It's written for somebody who can program a little and knows nothing about block devices.

## What's here

| Path | What |
| --- | --- |
| `manifest.yml` | the order of the chapters |
| `chapters/` | the chapters. A folder with the name of a chapter has its example scripts |
| `chapters/computer/make_files.py` | writes the made-up computer that all the examples use |
| `diagrams/` | the pictures, and `scripts/draw.py`, which draws them |
| `theme/` | the page design |
| `check_examples.py` | runs the examples |

## Building it

In the top folder of this repository:

```sh
./do docs
```

The result is in `outputs/manual`: `book.pdf`, `book.epub` and `web/index.html`. `TARGETS=web ./do docs` makes only what you name; `TARGETS=llms` makes one Markdown file, for a language model.

It needs [docpub](https://github.com/third-party-dev/docpub), as a program in your `PATH` or named by the variable `DOCPUB`, and Docker or Podman. If docpub is missing, the command says how
to get it. Nothing else is needed, and no other repository.

Its chapters are also a part of the bible, a volume with several manuals, in the repository `yannt-ws`. Its manifest there, `docs/bible.yml`, has an
entry `{manual: unipath, parts: [...]}`. A new chapter has to be named there too, under `parts` or under `skip`. Otherwise the build stops and says so.

## Checking the examples

Every command in the text has been run, and its output is what came out. To run them again:

```sh
./do check-docs
```

The examples need no root rights and no
real devices. `dev-testing.md` needs the Go program in `golang/dist`, and `dev-facts.md` needs `sfdisk`.
