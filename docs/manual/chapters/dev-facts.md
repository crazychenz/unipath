# Facts that hold still

<!-- files from: computer -->

unipath writes down facts such as sizes, dates and checksums, while other programs may be changing the same files. This chapter shows how it makes sure that they're right, and belong to the same moment.

> **The question.** unipath writes down facts about disks and files that other programs are using. How does it know that a fact is right, and that all of them are about the same moment?

## Before and after

In a photograph of a boulevard in Paris that Louis Daguerre took around 1838, the street is empty on a clear day. It must have been full of carriages. But the exposure took minutes, and whoever moved left no trace. Only a man on a corner, who was probably having his boots cleaned, held still. Reading a large file takes minutes as well, and a computer is a busy street. A checksum is a picture with a long exposure. It's only good if the file held still.

`hash_file` in `resolve/common.py` guards its picture in a simple way. It looks at the file before and after:

<figure>

![A file is looked at before and after it is read; if anything changed, the checksum is thrown away](../diagrams/unipath-hash.svg)

<figcaption>The date and the size are asked for twice. If they differ, there's no checksum.</figcaption>
</figure>

```python
before = os.fstat(handle.fileno())
...
result = hashing.compute(handle, algorithms)
...
after = os.fstat(handle.fileno())
if (result.size != before.st_size or after.st_size != before.st_size
        or after.st_mtime_ns != before.st_mtime_ns):
    res.warn("file changed while hashing ...")
    return None
```

Three things have to agree: the size at the beginning, the number of bytes that were read, and the size and date at the end. This script plays another program that adds a line to the letter while unipath is busy with it:

```console
$ python3 busy.py
dat:?is.size=6
['file changed while hashing (read 6 bytes, size was 6), hash omitted']
```

The checksum is gone. The size is still there, and it's the one from the first look, so it's already out of date. That's bad enough, but a wrong checksum would have been worse. Months later, somebody would compare it, and conclude that the file was tampered with.

There's one more detail in those lines. The questions go to the open file, `handle.fileno()`, and not to its name. While you're reading, somebody could put another file in its place under the same name. The open file stays the one you opened.

## Before the first byte

The date and the inode number in the step before come from an earlier look, at stop 2 of the tour. Between that look and the opening of the file there's a little time. A script can step in exactly there, and swap the file:

```console
$ python3 swap.py
inode in the chain is the file's: False
checksum in the chain: None
warnings: ['file changed before hashing, hash omitted']
```

If that went unnoticed, the chain would describe a file that never existed, with the inode number of the old letter and the contents of the new one. It takes bad luck, or somebody who tries often. But editors and package managers replace files in this way all the time.

So the open file is compared with the first look before anything is read. The inode number, the date and the size have to be the same. If one of them isn't, there's no checksum, and what remains in the chain is all from the first look. It's out of date, but it was true once, and all of it at the same moment.

## A table with a copy

A checksum can also be there already, and protect something for us. The partition table of modern disks, the GPT, has two of them, one for its header and one for the list of partitions. And because the start of a disk is a dangerous place, there's a complete copy of the table at the very end.

`gpt.py` makes use of all that. This script makes a disk in a file, with one partition. Then it damages first the table at the start, and then the copy too:

```console
$ python3 disks.py
5e2a9a6c-1f08-4b7d-8c41-0d52aa77f19b from the start of the disk
5e2a9a6c-1f08-4b7d-8c41-0d52aa77f19b from the copy
no table: primary: header CRC mismatch; backup: header CRC mismatch
```

If the start is damaged, the copy answers. If both are, there's no answer. The reader could have printed what it found in the damaged table, which was off by two bytes, and most likely the ID would even have been right. But most likely isn't what the user asked for.

If there's no sign of a GPT at all, that's not damage. Then it's probably the older kind of table, and `mbr.py` has a try. The code has two exceptions for this, `NotGPT` and `BadGPT`, so that "something else" and "broken" can't be mixed up.

## Bytes in a strange order

The ID in such a table has a trap for everybody who writes this for the first time:

```console
$ xxd -s 1040 -l 16 -g1 disk.img | cut -c11-57
6c 9a 2a 5e 08 1f 7d 4b 8c 41 0d 52 aa 77 f1 9b
$ python3 -c "from thirdparty.unipath.partition.gpt import guid_string as s; print(s(open('disk.img','rb').read()[1040:1056]))"
5e2a9a6c-1f08-4b7d-8c41-0d52aa77f19b
```

The first eight bytes are turned around in groups of four, two and two, and the last eight aren't. It's a leftover from the days when the first parts were numbers to a computer, and the rest just bytes. If you get it wrong, you'll have a perfectly good-looking ID, that no other program has ever seen.

## Limits for a hostile disk

A disk can have been prepared by somebody. The table says itself how many entries it has and how large each is, and both are numbers of 32 bits. Multiplied, that can be any size at all. So the code checks before it reads:

```python
if entry_size < 128 or entry_size % 8 != 0:
    raise BadGPT("bad entry size %d" % entry_size)
if num_entries * entry_size > MAX_ENTRIES_BYTES:
    raise BadGPT("entry array too large")
```

16 MiB is the limit, a thousand times more than a normal table needs. In Python the multiplication can't overflow. In Go it can, so that code has to make sure of its number types first.

> **Rule.** A fact that may be wrong is worse than no fact, because no one will check it again. Leave it out, and say that you did.

## What it guards against

| Danger | Guard |
| --- | --- |
| a file that's being written | size and date before and after; no checksum if they differ |
| a file that's swapped during reading | questions go to the open file |
| a file that's swapped just before | inode, date and size compared with the first look |
| something that isn't a plain file, such as a pipe that never ends | asked again after opening |
| a file too large to read | `--max-bytes`, `--no-hash` |
| a damaged table | two checksums, a copy, and no answer if both fail |
| a table with absurd numbers | limits before reading |
| a password in the mount options | only the user name is copied: `network_element` in `linux.py` |

One danger remains that nobody can guard against from here. A program can change a file and set its date back within the same moment, and the size may stay the same. The check would pass. If you need to be certain, take the disk out, or work on a copy that nobody can write to.

## Summary

A checksum takes time, and in that time a file can change. So unipath looks before and after, and throws the checksum away if there's any doubt. Partition tables bring their own checksums and a copy, and the code uses both. What can't be confirmed is left out.

## Try it

1. Run `unipath resolve` on a log file that's being written to. How often do you get a checksum?
2. Why isn't it enough to compare the size before and after? *(A change in the middle of a file leaves the size as it is.)*
3. Take the comparison out of `hash_file`, and run `swap.py` again. What does the chain claim?
