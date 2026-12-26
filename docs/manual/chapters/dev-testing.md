# Three programs, one answer

<!-- files from: computer -->

When HMS *Beagle* left England in 1831, with the young Charles Darwin on board, she carried 22 chronometers. The ship had been sent to measure longitudes around the world, and for that you need to know what time it is at home.

One clock is not enough, since you can't tell whether it's right. With two you know when one of them is wrong, but not which. With 22, some may stop and some may run fast, and you'll still know the time. When the ship came home after almost five years, only 11 were in full working order. The whole chain of measurements, once around the globe, was off by 33 seconds.

unipath has three clocks: one in Go, one in Python and one in Rust.

> **The question.** How do you test a program whose right answer depends on the computer it runs on? And what do you gain from having written it more than once?

## A computer made of files

You can't put an SSD, an encrypted volume and a file server into a test. So the program isn't allowed to look at the computer directly. Everything it wants to know goes through one small object, `Env`, that has a root folder. Normally that's `/`. In a test it's a folder with a made-up `/proc`, `/sys` and `/run`.

You've been using this all along. `--sysroot pc` is that root folder, and the computer in this manual is a relative of the ones in the tests. They're built by a class called `FakeSystem`, a few lines for each test:

```python
self.fake.node(8, 0, sys, {"device/model": "WDC WD10EZEX", "device/serial": "WD-1"})
self.fake.node(8, 1, sys + "/sda1", {"partition": "1"})
self.fake.udev(8, 1, {"ID_PART_ENTRY_SCHEME": "dos", "ID_PART_TABLE_UUID": "0a1b2c3d"})
self.fake.mount(8, 1, "/", d, "xfs", "/dev/sda1")
```

A disk, a partition, what udev knows, and where it's mounted. If somebody reports a wrong chain, ask them for these four things. Then their computer becomes a test, and it stays one after the bug is fixed.

It's a model, of course, and it only knows what somebody put in. The first real Windows computer will have surprises, because so far that part has only met models.

## The same question to two programs

Go and Python both have `unipath resolve`, and both can be pointed at the same made-up computer. Then you don't need to know the right answer:

```console
$ unipath resolve --sysroot pc {home,image,scratch,stick,team}/*.txt > python.txt 2>/dev/null; echo "exit $?"
exit 2
$ unipath-go resolve --sysroot pc {home,image,scratch,stick,team}/*.txt > go.txt 2>/dev/null; echo "exit $?"
exit 2
$ cmp python.txt go.txt && wc -l < go.txt
6
```

(`unipath-go` stands for the program in `golang/dist`.) Every byte is the same, for a file on an encrypted disk, on a stick, in an image, on a server and in memory. The exit status is, too.

`test_go_parity.py` does this for several computers and all output formats. The wording of warnings isn't compared. That's a decision, written down in `docs/notes/golang-v-python.md`, and it leaves both sides free to explain something better.

<figure>

![Three programs are compared through shared examples, and two of them directly](../diagrams/unipath-parity.svg)

<figcaption>All three have to agree with the shared examples. Go and Python are also compared with each other.</figcaption>
</figure>

## Examples that everybody shares

Rust has no `resolve`, so it needs another meeting point. `testdata/corpus.json` has several hundred steps, and for each the canonical and the brief form. The text was written by the Go program, and the others have to arrive at the same.

*But then you're only testing whether they agree with Go?* Yes, and it's worth being clear about that. If Go is wrong, everybody is wrong together. That's why the examples in the grammar are tested as well. They were written by people who thought about what the right answer is.

Is the collection any good? A collection of examples can be tested too. This script makes the writer worse on purpose, in one way at a time, and counts how many examples notice:

```console
$ python3 mistakes.py
as it is:                   0 of 424
' stays as it is:          19
keys aren't sorted:       200
~ is forgotten:            59
```

Every mistake is caught, and by more than one example. If you change a rule, try the same with yours: break it on purpose, and see whether a test complains. If none does, you've found out what to write next.

`selectors.json` is the second collection, for ranges and nodes. It also has steps that are wrong. All programs have to refuse those.

## Before you change something

```text
cd python    PYTHONPATH=src python3 -m unittest discover -s tests -t .
cd golang    scripts/build.sh test        in a container; see below
cd rust      cargo test
```

The Python tests take less than a second. To compare with Go as well, name the program:

```console
$ cd $UNIPATH/python; UNIPATH_GO_BIN=../golang/dist/unipath-linux-glibc-amd64 PYTHONPATH=src python3 -m unittest tests.test_go_parity 2>&1 | tail -1
OK
```

Without that variable, these tests are skipped, and the result says `OK (skipped=7)`. It's easy to read only the first word.

Two warnings. The container for Go sees only the folder `golang`, so at the moment the two tests with shared examples fail there, for want of the file. And the program in `golang/dist` isn't rebuilt by itself. If you change the Go code, build it first, or you'll be comparing Python with last month.

A change to the notation goes in this order: the grammar in the README, an example, then the programs, one after the other. Until all of them are done, a test should be failing. That's what it's for.

> **Rule.** Two programs that agree may both be wrong. Two that disagree have found a mistake for you, and it cost nothing.

## Summary

The program sees the computer through one small window, so a test can put another computer behind it. Go and Python are asked the same questions and compared byte for byte. All three have to agree with a shared collection of examples, and with the grammar's own. What no test has seen yet is a real Windows computer.

That's the end of the tour. If you've come this far, you know this program about as well as anybody. There's a gap in a chapter not far from here that's waiting for someone.

## Try it

1. Add a second disk to the computer of the examples, with a file system of your choice. Do both programs still agree?
2. Change `encode.py` so that `+` is encoded. How many tests fail? *(Then decide what the grammar says about it, and put it back.)*
3. Which bug would neither of the comparisons find? *(One that was made in the grammar, and faithfully copied three times.)*
