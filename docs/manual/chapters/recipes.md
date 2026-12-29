# Unipaths at work

<!-- files from: computer -->
<!-- files from: keys -->

In 1985, the Getty Museum in California bought a Greek statue of a young man, more than 2,500 years old, or perhaps not. It came with papers that told its history. One was a letter from 1952, by a respected scholar.

The letter had an address on it, with a postal code. When somebody checked, that code turned out to be from 1972. A letter of 1955 named a bank account that was only opened in 1963. The papers were forged. What that says about the statue is still being discussed, and the museum's catalog gives both possibilities: about 530 BC, or modern forgery.

What gave the letters away weren't the important statements in them. It was small print that nobody had thought about, and that could be compared with something else. The recipes in this chapter are about small print: what to write down while it costs you nothing, so that you can compare it later.

> **The question.** What can you do with a unipath that you can't do with a file name?

## Keep a record of what you tested

You test a model, and write a report. Half a year later somebody asks whether the model in the report is the one that's running now. Save its unipath next to your results:

```console
$ unipath resolve --sysroot pc home/models/bias.safetensors > tested.txt
```

When the question comes, resolve the file again and compare. The script `compare.py` is the one from the chapter on keys:

```console
$ unipath resolve --sysroot pc home/models/bias.safetensors > now.txt; python3 compare.py tested.txt now.txt
corroborated: is.inode, is.mtime, is.hash, is.size
$ python3 tamper.py home/models/bias.safetensors
$ unipath resolve --sysroot pc home/models/bias.safetensors > now.txt; python3 compare.py tested.txt now.txt
conflict: is.hash
```

`tamper.py` changed one byte in the last number of the file, and then set the date back so that it wouldn't show. The name, the size and the date are what they were. Only the checksum isn't.

A checksum alone would have found that, too. But then you'd only know that there's a file with other contents. Here you know that it's *the* file, in the same place, and that its contents were changed.

## Find copies

The last step of a chain describes the contents. Everything before it is the place. If you sort files by the last step, you get the copies, and the rest tells you where each one is:

```python
# copies.py
"""Finds files with the same contents, wherever they are. Usage: copies.py FILE..."""
import sys
from collections import defaultdict

from thirdparty.unipath import Form, ResolveOptions, resolve_path

found = defaultdict(list)
for path in sys.argv[1:]:
    # The last step has the checksum, and the others are the place.
    chain = resolve_path(path, ResolveOptions(sysroot="pc")).chain
    found[chain[-1].filter("is.hash")].append(chain[:-1])
for checksum, places in found.items():
    if len(places) > 1:
        print(checksum[:24] + "...", "is in", len(places), "places:")
        for chain in places:
            first, last = chain[0], chain[-1]
            print("   %d steps, from %s to %s:/%s" % (
                len(chain), first.scheme(Form.BRIEF), last.driver, last.name))
```

```console
$ python3 copies.py */*.txt home/models/*
sha256:::5891b5b522d5df0... is in 3 places:
   5 steps, from nvme to ext4:/letter.txt
   6 steps, from nvme to iso9660:/letter.txt
   3 steps, from usb to vfat:/letter.txt
```

Three copies sound safe. But look at the second one. It isn't on another disk. It's in an image that's on the same disk as the first, so if that disk breaks, you'll lose both. In a list of file names you'd never see that.

## List what's in an archive, all of it

An archive can have two files with the same name. If you unpack it, the later one replaces the earlier one, and you never learn that there were two. In a list of unipaths each has its own address:

```python
# inventory.py
"""Prints a unipath for each file in a tar. Usage: inventory.py FILE.tar"""
import sys
import tarfile
from collections import Counter
from pathlib import Path

from thirdparty.unipath import Chain, native, ns

path = Path(sys.argv[1])
archive = Chain.of(native("file", path="/%s" % path))
seen = Counter()
for entry in tarfile.open(path):
    seen[entry.name] += 1
    print(archive + ns("tar", "/" + entry.name,
                       id_occurrence=seen[entry.name], is_size=entry.size))
```

```console
$ python3 inventory.py stick/old.tar
file:/stick/old.tar#ns+tar:/notes.txt?id.occurrence=1&is.size=10
file:/stick/old.tar#ns+tar:/plan%20%232.txt?id.occurrence=1&is.size=9
file:/stick/old.tar#ns+tar:/notes.txt?id.occurrence=2&is.size=11
```

Now both versions can be looked at, without unpacking anything:

```console
$ tar -xOf stick/old.tar --occurrence=1 notes.txt
first try
$ tar -xOf stick/old.tar --occurrence=2 notes.txt
second try
```

The number in the address is the one that `tar` wants to hear. If an address doesn't say which, the last is meant, since that's the one you'd be left with after unpacking.

## Quote a finding so that it can be checked

You've found something odd in a model, and somebody else is going to look at it. "Around the middle of the third layer" isn't enough. Give them three things: which file, which place in it, and what you saw there.

```text
File:   dev+nvme:/...#ns+ext4:/models/bias.safetensors
        dat:/?is.hash=sha256:::1550d5c5...&is.size=148
Place:  ns+safetensors:/bias               by name
        dat+slice:/?offset=140&length=8    by offset
Seen:   00 00 00 3f 00 00 80 be
```

The two ways to say the place are not a luxury. The name relies on what the file's header says, and the header may be exactly what's wrong. If the two lead to different bytes, that's a finding of its own.

Your reader can look at both with what every Linux has, the checksum first and then the eight bytes from 140 on:

```console
$ f=home/models/bias.safetensors; sha256sum < $f | cut -c1-16; tail -c +141 $f | head -c 8 | xxd
cbb5d1a58e88ec30
00000000: 0000 003f 0000 8001                      ...?....
```

(The checksum isn't the one above, and the last byte is `01` and not `be`: `tamper.py` was here. Programs that follow unipaths, such as pparse, compare the checksum by themselves.)

## Say where evidence came from

If you examine a disk, you'll usually work on a copy, an image. Then there are two places to write down: the one in the image, and the one the image was in. With unipaths this happens by itself. You saw it with the letter in `image`:

```console
$ unipath resolve --sysroot pc --no-hash image/letter.txt | tr '#' '\n' | grep ^ns
ns+ext4:/backup.img?is.inode=3450331&is.mtime=1764323998
ns+iso9660:/letter.txt?is.inode=3450336&is.mtime=1764323998
```

The chain goes through the image file. If there are three images of the same disk, from March, June and September, the three letters in them have three addresses.

Write down hints as well, even if they prove nothing. Serial numbers, disk labels and dates are the small print. You don't know today which of them will matter.

## Send an address without sending a key

A link to a file in cloud storage is often signed: anybody who has the link can download the file, for as long as the signature is valid. The address and the permission are in one string. Before you send it, take them apart:

```python
# shareable.py
"""Takes the signature out of a signed web address, and leaves the rest as it is."""
import sys
from dataclasses import replace

from thirdparty.unipath import Chain, parse_chain

first, *rest = parse_chain(sys.argv[1])
keys = [k for k in first.native_keys if not k.key.lower().startswith("x-amz-")]
print(Chain([replace(first, native_keys=keys), *rest]))
```

```console
$ python3 shareable.py 'https://models.example.com/v3/model.zip?versionId=7&X-Amz-Expires=3600&X-Amz-Signature=5e2a9a6c#ns+zip:/model.safetensors'
https://models.example.com/v3/model.zip?versionId=7#ns+zip:/model.safetensors
```

What's left is still a complete address. Whoever has their own login can go there. The version stays, because it says which file is meant. Which keys are secrets depends on the service, so for another one you'd need another list. unipath can't know, and doesn't try.

> **Rule.** Write down where, what and how you'd know, at the time you look. Later you can only write down what you remember.

## Summary

A unipath separates the place from the contents, and that's what the recipes use. Compare the place, and you'll know whether it's the same file. Compare the last step, and you'll find copies and changes. Add steps, and you can point into archives and models. Leave out signatures before you send one on.

## Try it

1. Write a script that takes a list of saved unipaths and says which files have changed since. Which file would you rather not find on that list?
2. Which of the recipes work without a checksum? *(The list of an archive, the origin of evidence and the address without a key. A record without a checksum would still notice a new size or date, as long as nobody has been careful.)*
3. Use `inventory.py` on a tar of your own that was made with `tar -rf`, which adds files to an existing archive.
