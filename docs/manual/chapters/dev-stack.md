# Down the stack

<!-- files from: computer -->

In the 1870s, Heinrich Schliemann dug for Troy. There was a hill in Turkey with several cities in it, one built on the ruins of the other, and he was sure that Homer's Troy had to be near the bottom. So he had a wide trench dug straight through the upper layers. Near the bottom he found gold, and called it the treasure of Priam, the king in Homer's story.

The gold was a thousand years too old. The city he'd been looking for was in one of the layers that his workers had dug away.

Under a file there are layers too, and each was put there for a reason. A program that digs for the disk and misses one of them has a clean, plausible and wrong answer.

> **The question.** A file system is on a device, which may be on another device. How do you find all layers, in the right order, and what do you do about one that you can't identify?

## Going down, coming up

In Linux, each block device has a number, and a folder in `/sys` that tells what it is. The walk begins with the number that's in the mount table:

<figure>

![The walk down through the devices, and the steps that are added on the way back](../diagrams/unipath-stack.svg)

<figcaption>The question goes down on the left, the steps come up on the right.</figcaption>
</figure>

The core of it is one function that calls itself. Without the error handling it looks like this:

```python
def dev_chain(self, major, minor, level):
    if is_partition:
        parent, parent_ok = self.dev_chain(*number_of_the_disk, level + 1)
        return parent + [self.part_element(...)], parent_ok
    if name.startswith("loop"):
        return self.loop_chain(...)     # under it is a file
    if name.startswith("dm-"):
        return self.dm_chain(...)       # encryption or a volume
    if name.startswith("md"):
        return self.md_chain(...)       # several disks as one
    return [the_disk], True             # nothing under it: a root
```

Each branch asks for what's below first, and adds its own step at the end. That puts the root in front.

Every function returns two things: the steps, and whether they're complete. The second value is passed up through all levels, and one `False` anywhere makes the chain partial. It would be simpler to raise an error. But then the user would get nothing at all, and seven known layers out of eight are worth having.

## Who is this disk?

For the root, unipath would like to have a name that says how the disk is connected: `nvme`, `sata`, `usb`. Linux doesn't have a file that says so. What it has is the place of the device in `/sys`, and in that path you can read what it's plugged into:

```console
$ readlink pc/sys/dev/block/8:16 pc/sys/dev/block/259:0
../../devices/pci0000:00/0000:00:14.0/usb1/1-1/host6/block/sdb
../../devices/pci0000:00/0000:00:1d.0/nvme/nvme0/nvme0n1
```

A disk under `usb1` is a USB disk, and `sd` in the name tells you nothing, since SATA disks are called that too. `classify` in `resolve/sysfs.py` has the list of patterns. If none fits, the driver is just `disk`, with a warning. That's still a root, and it's an honest one.

## Which partition is this?

The number of a partition is easy to get. The better key is its ID, which stays when the partitions are renumbered. There are two ways to it:

1. udev has read it already, when the disk was plugged in. That's quick, and anybody may look at it.
2. The partition table on the disk has it, but usually only root may read that.

unipath tries them in this order. If it only learns which kind of table it is, it leaves out the ID, keeps the number, and says so. In that case the step is weaker, but it's not wrong. If it doesn't even learn that, it can't write the step at all. We'll come back to this.

When it reads the table itself, it looks for the partition by the place where it starts, and only then by number. A number can be off, if the table was changed after the disk was plugged in. The place where a partition starts is harder to get wrong.

## Under the loop

A loop device makes a file look like a disk. Its folder says which file. unipath then resolves that file from the start, and puts the result in front:

```python
chain = list(sub.elements)
if chain and chain[-1].type is ElementType.DAT:
    chain.pop()  # the dat carries only the size; the next element consumes the select
return chain, not sub.partial
```

*Could that go on forever?* Let's try. We'll claim that the file behind the image is the letter that's in the image:

```console
$ echo "$PWD/image/letter.txt" > pc/sys/devices/virtual/block/loop0/loop/backing_file
$ unipath resolve --sysroot pc -bl image/letter.txt 2>/dev/null; echo "exit $?"
iso9660:/letter.txt?is.inode=3453701&is.mtime=1764323998
iso9660:/letter.txt?is.inode=3453701&is.mtime=1764323998
iso9660:/letter.txt?is.inode=3453701&is.mtime=1764323998
iso9660:/letter.txt?is.inode=3453701&is.mtime=1764323998
iso9660:/letter.txt?is.inode=3453701&is.mtime=1764323998
iso9660:/letter.txt?is.inode=3453701&is.mtime=1764323998
iso9660:/letter.txt?is.inode=3453701&is.mtime=1764323998
iso9660:/letter.txt?is.inode=3453701&is.mtime=1764323998
iso9660:/letter.txt?is.inode=3453701&is.mtime=1764323998
dat:?is.hash=sha256:5891b5b522d5df086d0ff0b110fbd9d21bb4fc7163af34d08286a2e846f6be03&is.size=6
exit 2
```

A real system wouldn't let you set this up, but files in `/sys` can be wrong, or somebody can change something while you're looking. Eight levels of files are followed, and sixteen levels of devices. Then unipath gives up, and what it has is partial. It's an ugly answer to an impossible question. What matters is that it arrives.

## When it forks

A chain is a line. Some volumes are spread over several disks, and then there's more than one device below. The code takes the first, adds a warning, and returns `False`:

```python
chain, ok = self.dev_chain(slaves[0][0], slaves[0][1], level + 1)
if len(slaves) > 1:
    self.warn("%s spans %d underlying devices; the chain follows only the first" ...)
    ok = False
```

That's a limit of the notation, and not one of the program. A tree would be exact. It would also be something that you can't write in one line or type into a shell, and most volumes have just one disk.

## The missing layer

Now for Schliemann's mistake. We take away udev's notes about the partition. The disk can't be read either, so nobody can say what kind of partition it is:

```console
$ rm pc/run/udev/data/b259:2
$ unipath resolve --sysroot pc -bl home/letter.txt | cut -c1-72; echo "exit ${PIPESTATUS[0]}"
unipath: home/letter.txt: warn: partition table type of nvme0n1p2 unknown: no udev data and cannot read the disk ([Errno 2] No such file or directory: 'pc/dev/nvme0n1')
unipath: home/letter.txt: partial: the chain below has steps missing
nvme:?hint.model=Samsung%20SSD%20980&hint.serial=S64DNX0T123456
unknown:
luks:?id.uuid=01234567-89ab-cdef-0123-456789abcdef
lvm:?id.name=laptop/home&id.uuid=AbCdEf-GhIj-KlMn-OpQr-StUv-WxYz-012345
ext4:/letter.txt?is.inode=3453694&is.mtime=1764323998
dat:?is.hash=sha256:5891b5b522d5df086d0ff0b110fbd9d21bb4fc7163af34d08286
exit 2
```

The second line is the hole. `dev+unknown:/` stands for a step that must be there and can't be named. Without it, the chain would claim that the encrypted container is directly on the SSD, and nobody would object, since a container *may* be directly on a disk. With it, `validate` refuses the chain: a step is missing here.

The warning says what happened, and the exit status is 2. But a program may save only the line, and then the line has to tell the truth by itself. If you work on this code, treat that as the most dangerous thing in it. A function that gives up on a layer hands back what's below through `with_gap`, which adds the mark, and the flag beside it.

Nothing is added if there's nothing below. A chain that begins with `ext4` or `lvm` shows by itself that its start is missing, because neither can be first.

> **Rule.** An answer with a hole in it must not look like an answer without one.

## What it guards against

| Danger | Guard |
| --- | --- |
| devices that refer to each other | at most 16 levels |
| images within images | at most 8 files |
| an image that was deleted while it's mounted | Linux marks it `(deleted)`; warning, partial |
| virtual devices without anything behind them | a list of names: `nbd`, `zram`, `ram`; warning, partial |
| an unknown kind of layer | warning, partial; what's below is kept, with `dev+unknown:/` after it |
| a value in `/sys` that isn't a number | checked before it's used; that fact is left out |

## Where it is in the code

| What | Where, in `resolve/` |
| --- | --- |
| the walk | `dev_chain`, `disk_chain` in `stack.py` |
| files under loop devices | `loop_chain` |
| encryption, logical volumes, arrays | `dm_chain`, `md_chain`, `below` |
| partitions | `part_element`, `read_table` |
| how a disk is connected | `classify` in `sysfs.py` |

In Go, it's the same functions in `internal/probe/linux/stack.go`.

## Summary

The walk goes from the file system down to a device with nothing under it, and adds the steps on its way back. Each function returns what it found and whether that's all. Loops are cut off by counting. A layer that can't be identified is left out with a warning, and then the exit status is all that keeps the result from looking complete.

## Try it

1. Restore the computer with `python3 make_files.py .`, and give the USB stick no entry in `pc/run/udev`. What happens to its serial number?
2. Why does `loop_chain` turn off the checksum for the file behind the image? *(It could be a disk image of a terabyte, and the checksum would describe the whole image, not your file.)*
3. Pass the line with `unknown:` to a program that doesn't know the mark. What should it do? *(It has no driver of that name, so it can't follow the chain any further. That's the right answer, for the wrong reason.)*
