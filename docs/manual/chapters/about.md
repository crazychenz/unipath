# About this manual

You need to be able to run a command in a terminal and to read a little Python. You don't need to know how disks are organized or
what's inside an archive. Both are explained when they come up.

The first part is for everybody: what a unipath is, how to read one, why it looks the way it does, and what it's good for. The second part is for
people who want to change the code, or who like to know what's behind the panel. You can stop between the two.

Every command was run, and what follows it is what it printed. A line with `...` marks a cut. Each chapter ends with a few exercises, with short answers in
italics where there's one right answer.

## The computer in the examples

A tool that describes disks prints other things on your computer than on anybody else's. So the examples run on a computer that's made of files. The script
`chapters/computer/make_files.py` builds it in a folder:

```text
python3 make_files.py .
```

You get five folders, which play the disks, and `pc`, which holds copies of the files in which Linux describes them. The option `--sysroot pc` makes unipath read those. Leave it
out, and the same commands describe the computer you're sitting at.

One number will still be different for you: `is.inode`, which a file system hands out as it likes.

## What exists and what doesn't

This manual describes version 0.1.1, in December 2026. The grammar is a working draft, and parts of it are rules without a program behind them. Those places say so, and the chapter on the design has
a list.
