# Where is it, exactly?

<!-- files from: computer -->

The best pictures of the first walk on the Moon were never on television. They were recorded on magnetic tape at the stations that received them, along with the telemetry of the flight. What the world watched was a converted copy, a good deal worse.

Decades later, people went looking for those tapes. They searched archives and depots, and followed the paperwork. In 2009 NASA reported how it had ended: the tapes had probably been erased and used again, along with many others, at a time when tape was scarce.

Nobody had decided to destroy the pictures. There were tapes with numbers, and somewhere there was a note about what had been on them, and the two had drifted apart. It's a very ordinary way to lose something. You still have all the parts, and no longer know which is which.

> **The question.** You found something in a file. How do you write down where it was, so that it can still be found next year, on another computer, by somebody who can't ask you?

## Three letters

Here's a small computer. It has a folder `home` on its own disk, a USB stick that shows up as `stick`, and a mounted disk image that shows up as `image`. In each there's a letter:

```console
$ sha256sum */letter.txt | cut -c1-16,65-
5891b5b522d5df08  home/letter.txt
5891b5b522d5df08  image/letter.txt
5891b5b522d5df08  stick/letter.txt
```

Three files with the same name and the same bytes. Now imagine a report that says: "The file `letter.txt` was found on the computer." Which one?

You could write the whole path, `/home/ana/stick/letter.txt`. That's better, until the stick is pulled out and plugged in somewhere else. A path like that says where something *appeared* on one day, on one machine. The next stick would appear in the same place.

What doesn't change is the stick. So ask for that:

```console
$ unipath resolve --sysroot pc --brief --lines stick/letter.txt
usb:?hint.model=Flash%20Disk&hint.serial=AA0001
mbr:?hint.signature=0a1b2c3d&id.index=1
vfat:/letter.txt?is.inode=3447143&is.mtime=1764237598
dat:?is.hash=sha256:5891b5b522d5df086d0ff0b110fbd9d21bb4fc7163af34d08286a2e846f6be03&is.size=6
```

(This computer is made of files, so that you'll see the same as the book. The script `make_files.py`, in the unipath repository under `docs/manual/chapters/computer`, builds it. The option `--sysroot pc` makes unipath look there. Without it, the command describes your own computer.)

Read it from the top. There's a USB device, a "Flash Disk" with a serial number. On it there's an old kind of partition table, and we take partition 1. In that, there's a FAT file system, and in there a file called `letter.txt`. The last line describes what's in it: six bytes, with this checksum.

This is a **unipath**. Each line is one step, and each step says what you take out of the one before it. Nothing in it depends on where the stick was plugged in.

## The same question for the others

The letter in `home` has a longer way to go:

```console
$ unipath resolve --sysroot pc --brief --lines home/letter.txt
nvme:?hint.model=Samsung%20SSD%20980&hint.serial=S64DNX0T123456
gpt:?id.guid=5e2a9a6c-1f08-4b7d-8c41-0d52aa77f19b&id.index=2
luks:?id.uuid=01234567-89ab-cdef-0123-456789abcdef
lvm:?id.name=laptop/home&id.uuid=AbCdEf-GhIj-KlMn-OpQr-StUv-WxYz-012345
ext4:/letter.txt?is.inode=3447137&is.mtime=1764323998
dat:?is.hash=sha256:5891b5b522d5df086d0ff0b110fbd9d21bb4fc7163af34d08286a2e846f6be03&is.size=6
```

An SSD, its second partition, an encrypted container in it, a logical volume in that, and only then a file system. You don't have to know what all of these are, and most people who use such a laptop don't. It's how many Linux laptops are set up. If you ever have to find this file with the disk on a table and the laptop in pieces, these are the steps, in order.

And the third one:

```console
$ unipath resolve --sysroot pc --brief --lines image/letter.txt | cut -c1-90
nvme:?hint.model=Samsung%20SSD%20980&hint.serial=S64DNX0T123456
gpt:?id.guid=5e2a9a6c-1f08-4b7d-8c41-0d52aa77f19b&id.index=2
luks:?id.uuid=01234567-89ab-cdef-0123-456789abcdef
lvm:?id.name=laptop/home&id.uuid=AbCdEf-GhIj-KlMn-OpQr-StUv-WxYz-012345
ext4:/backup.img?is.inode=3447141&is.mtime=1764323998
iso9660:/letter.txt?is.inode=3447146&is.mtime=1764323998
dat:?is.hash=sha256:5891b5b522d5df086d0ff0b110fbd9d21bb4fc7163af34d08286a2e846f6be03&is.si
```

Look at the two lines that name something in a file system. The letter is in a file system, which is in the file `backup.img`, which is in a file system on the SSD. So the letter in `image` isn't on a disk of its own at all. The path leads through a file, and out on the other side.

<figure>

![The way from a disk to six bytes of a letter, one step inside the other](../diagrams/unipath-layers.svg)

<figcaption>Every step is inside the one before it. A file path covers only the part in the middle.</figcaption>
</figure>

## Going on where the file begins

Why stop at the file? A file can be an archive, and there's something in that. An archive can hold a model, and the model has tensors. To unipath these are more steps of the same kind:

```text
...#ns+ext4:/models/delivery.tar.gz#dat+gzip:/#ns+tar:/release.zip#ns+zip:/model.safetensors#ns+safetensors:/bias
```

Written in one line, the steps are joined with `#`. After the file system comes a file, and then it's unpacked, a ZIP is taken out of the tar, a model out of the ZIP, and out of the model a tensor called `bias`, which is eight bytes long.

Those eight bytes have an address now. It begins at a piece of hardware with a serial number, and it ends at two numbers in a neural network. The program unipath works out the first half, down to the file. The second half is work for a program that understands formats, and pparse does it. The two halves are written in the same way, so that they fit together.

> **Rule.** An address says how to get there from something that everybody can find, one step at a time, and leaves out nothing.

## What it isn't

A unipath doesn't open anything by itself. It's a name, like a web address, and somebody has to follow it. It isn't a backup either. If the stick is lost, a very exact description of the stick won't bring the letter back.

But it does keep the two parts together that got separated in the story of the tapes: where the thing is, and how you'd recognize it. If somebody has a stick with another serial number, or a letter with another checksum, they'll know that they aren't there yet.

## Summary

A file path tells you where something appeared on one computer. A unipath tells you where it is: a chain of steps that begins at a device, goes through partitions and file systems to a file, and on into archives and models. Each step is taken out of the one before it. The last ones can carry a checksum, so that you'll know the thing when you see it.

Next, let's take one of those lines apart.

## Try it

1. Run `unipath resolve --brief --lines` on a file of your own, without `--sysroot`. How many steps are there between the disk and the file system? Before you show the output to anybody, look at what it says about your computer.
2. The letters in `home` and `image` have the same content. Which steps do their unipaths share? *(The first four, down to the logical volume.)*
3. Copy a file to a stick and resolve both. Which parts of the last two lines are the same? *(The checksum and the size, and the date if the copy kept it. The inode number isn't.)*
