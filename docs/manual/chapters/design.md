# The design of unipath

At the end of the nineties, the file manager of the KDE desktop could do a neat trick. You gave it this address, which is from its documentation:

```text
file:/tmp/kde.tgz#tar:/kfm.rpm#rpm:/doc/index.html
```

It opened a compressed archive, found a software package in it, opened that too, and showed you a page of its manual. Nothing had to be unpacked first. It was a lovely idea, and KDE has since moved on to another notation.

It had a weak spot, and the same page of documentation shows it. In a web address, a `#` already means something: a place on the page, as in `index.html#section`. So the last `#` of a chain could be a step or a place, and a program had to guess. A good idea was living in somebody else's syntax, and it was only a guest there.

> **The question.** If you were to do it again, for everything from a disk to a tensor, which decisions would you have to get right?

## Steps with a type

The first decision was to give every step a type: device, data or namespace. It seems like extra typing. What you get for it is that a machine can check a chain without opening anything:

<figure>

![Which type of step can follow which](../diagrams/unipath-types.svg)

<figcaption>What each kind of step takes, and what it gives. Selecting a name turns a namespace into data without a step of its own.</figcaption>
</figure>

A partition table takes a device or data, and gives a device. A file system takes a device or data, and gives names. A decompressor takes data and gives data. Three types and a handful of arrows cover hardware, disk images, archives and models. When a new format comes along, it doesn't need a new rule. It only has to say which arrow it is.

Look at the arrow from data to device. A disk image is a file, and a file is data, and a partition table accepts data. So there's no step called "mount this image", because an image needs none. If you're ever in doubt whether a notation has the right parts, look for the things that turned out to be unnecessary.

## A beginning

A chain begins with something that stands by itself: a physical device, a remote place like a bucket, or a `file:` URL. The computer that found it isn't part of the address. That's why the stick in the first chapter keeps its address when it's plugged in somewhere else.

A chain without a real beginning is called **partial**. It can still be useful, but it isn't an address, and a tool has to say so.

## The hash sign, all of it

Unipath uses the same `#` as KDE did. The difference is that it uses it up. Within a unipath, a bare `#` is always the end of a step, and there's no such thing as a place on the page. A `#` in a name is `%23`. There's nothing left to guess.

This has a price. A chain isn't a valid web address as a whole, only each step is. If you hand one to a library for URLs, it takes everything after the first `#` for a place on a page, and won't look at it. So programs should pass a chain on as a list of steps. The single line is for people, and for storing.

## Names stay as they are

`//etc/passwd` and `/etc/passwd` are different names, and nothing is tidied up. You've seen why: an archive can contain both.

The same goes for whatever a system already has a notation for. Windows writes the second stream of a file as `doc.txt:Zone.Identifier`, and discs write versions as `;1`. These stay in the path, spelled as their users spell them. A key is only invented where the system has no way of saying it, such as for the second of two entries with the same name in a tar.

## Address and evidence apart

Other systems put everything that describes a file into its address. Then a file that was edited has a new address, and two investigators who noted different facts have two addresses for one file. The four prefixes keep these apart, so the address of a thing can stay the same while the thing changes.

The set of prefixes is closed. New drivers can bring new keys, but they can't bring a fifth prefix. A program from this year can therefore read a unipath from any later year, and still know which keys are part of the address, even if it knows none of them. Unknown keys always make things look more different, and never more alike.

## Nothing that moves

There's no `latest` and no `today` in a unipath. If an archive has the same name twice, the brief form may leave out which one you mean, and then it's the last. That's a fixed rule. The canonical form writes even that down. An address that's stored in a database for ten years must not mean something else because somebody added a file.

> **Rule.** Everything that a stored address relies on has to be in the address.

## One number for each thing

Long addresses are clumsy in a database. So the grammar plans a short one: each step of a chain gets a **UUID**, a number of 128 bits, that's computed from the UUID of the step before and the address part of its own step. Facts and hints stay out of it. Two people who write down the same address get the same number without ever having talked, and the number doesn't change when the file does.

Only the first step can't be computed, because there's nothing before it. A disk gets a random number when it's first seen, and somebody has to remember which disk that was. That somebody is called an **index**. A chain can begin at an index instead of at a device:

```text
unipath://7f3a9c1e-4b2d-4c8e-9a51-2d6f0b8e13aa.idx.example.com/data/a.zip#ns+zip:/b.txt
```

This is an **anchor**: "the thing that `idx.example.com` knows under this number, and in it...". You can write and read anchors today. There's no index yet that would answer.

## The neighbors

None of this came from nowhere. Three systems had solved parts of it:

| System | What it does | What it doesn't |
| --- | --- | --- |
| **KDE's nested URLs** | chains with `#`, down into archives | no devices, no facts; the last `#` was ambiguous |
| **UEFI device paths** | what your computer's firmware uses to name the disk it starts from: a chain of devices, with a partition's number and ID side by side | ends at the file |
| **dfVFS** | chains of layers for forensic tools, from disk images to files in archives, and it can open them | no remote places; two paths are equal only if every character is |

If you work in forensics, dfVFS is the closest relative, and it does something that unipath doesn't: it reads all those disks and file systems. A unipath is only the name. The two should get along well, since the layers are nearly the same.

## What exists today

The grammar is a draft, and the programs are behind it. This is the state of version 0.1.1:

| Part | State |
| --- | --- |
| writing and reading unipaths | works: Python and Rust do both, Go only writes |
| `unipath resolve`, from a file to its unipath | works on Linux; written for Windows, but never run there |
| checking a chain (what follows what) | works, in Python |
| byte ranges, steps into model files | a draft that all three programs know; pparse follows them |
| steps for ZIP, tar, gzip | written and read in canonical form; not in the registry, so they can't be shortened or checked |
| comparing | rules only |
| UUIDs, index, anchors that lead somewhere | rules only |

A step into an archive always needs its type for now: `ns+zip:/b.txt`. The brief `zip:/b.txt` is a unipath by the grammar, and the programs refuse it:

```console
$ python3 -c "from thirdparty.unipath import parse_chain; parse_chain('file:/a.zip#zip:/b.txt')" 2>&1 | tail -1
thirdparty.unipath.parse.ParseError: element 1: unknown scheme 'zip' (write type+driver, or parse with strict=False) (in 'zip:/b.txt')
```

## Summary

Every step has a type, so chains can be checked. `#` separates steps and does nothing else. Names are taken as they are. The address is kept apart from what was observed, and nothing in it depends on when you read it. Two parts of the plan, comparison and numbers for things, are on paper and wait for a program.

That's enough design for a while. The next chapters are about using it.

## Try it

1. Is `dev+nvme:/#ns+zip:/a.txt` a chain that makes sense? Go by the arrows in the figure. *(No. A ZIP takes data, and an SSD is a device.)*
2. A web address may end in `#section`. What happens to that part when the address becomes the first step of a unipath? *(By the grammar it's dropped. It never selected any bytes: a browser doesn't even send it to the server. The programs don't do that for you yet. They take `section` for a step, and refuse it.)*
3. Somebody proposes a key `id.newest=true`. What's wrong with it?
