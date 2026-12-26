# From a file to its unipath

<!-- files from: computer -->

In 1972, a space probe called Pioneer 10 left for Jupiter, and after that for nowhere in particular. In case anybody should ever find it, it carries a small gold-colored plaque with an address. How do you write the address of the Sun for somebody who's never heard of it?

Frank Drake drew fourteen lines from one point, one for each of fourteen pulsars. Pulsars are stars that blink, each at its own steady rate, and the rates were written along the lines. Whoever finds enough of these stars can work out where the lines meet. Fourteen are more than you need, on purpose. Some of them might not be visible from where the finder is.

`unipath resolve` does the same for a file. It looks for whatever stays put and can be recognized, and writes down more than it needs.

> **The question.** You have a file on a running computer. What does unipath find out about it, where does it get that, and what does it do when it can't?

## What it looks at

Let's take one, and ask where every bit of it comes from. That's the option `--json`:

```console
$ unipath resolve --sysroot pc --json stick/letter.txt > stick.json
$ python3 sources.py stick.json
dev+usb   hint.model      Flash Disk                           sysfs
dev+usb   hint.serial     AA0001                               udev
dev+mbr   id.index        1                                    sysfs
dev+mbr   hint.signature  0a1b2c3d                             udev
ns+vfat   is.inode        3447228                              stat
ns+vfat   is.mtime        1764237598                           stat
dat       is.hash         sha256:::5891b5b522d5df086d0ff0b     read
dat       is.size         6                                    stat
```

The script only picks out three columns. The first is what was learned, and the last is who said it:

| Source | What it is |
| --- | --- |
| `sysfs` | the folder `/sys`, in which Linux describes its devices |
| `udev` | the notes that the system took when a device was plugged in |
| `dm` | the layer of Linux that runs encrypted disks and logical volumes |
| `gpt` | the partition table, read directly from the disk |
| `mountinfo` | the list of what's mounted where |
| `stat` | what the file system says about the file |
| `read` | the file's own bytes |

All of these are files and simple questions. unipath doesn't start any other program. It also doesn't need to be root. As root it may learn a bit more, since a normal user can't read the disk directly.

`--json` also has the chain itself, in both forms, and the actual path if you gave it a link.

## Choosing what you get

These are the options you're likely to use:

| Option | What it does |
| --- | --- |
| `-b`, `--brief` | the brief form |
| `-l`, `--lines` | one step per line |
| `-j`, `--json` | everything, for programs |
| `-n`, `--no-hash` | don't read the file |
| `--max-bytes N` | don't read files larger than this |
| `--hash md5,sha256` | which checksums; also `sha1`, `sha512`, `crc32` |
| `-P`, `--no-follow` | describe a link itself, and not what it points to |
| `-s`, `--strict` | treat every warning as an error |

Think of `--no-hash` when you have large files. A checksum means reading everything, and for a model with 200 GB that takes a while. Without it you still get the address and the size:

```console
$ unipath resolve --sysroot pc --no-hash -bl home/models/bias.safetensors | tail -2
ext4:/models/bias.safetensors?is.inode=3447162&is.mtime=1764323998
dat:?is.size=148
$ unipath resolve --sysroot pc --hash crc32,md5 -bl home/models/bias.safetensors | tail -1
dat:?is.hash=crc32:7ddc22a4,md5:c9d41c208d84cbba13428b56cdc86ae4&is.size=148
```

## When it can't

Some files aren't on a disk. `/tmp` is often in memory, and nothing in there survives a restart:

```console
$ unipath resolve --sysroot pc -bl scratch/notes.txt 2>/dev/null; echo "exit $?"
ns+tmpfs:/notes.txt?is.inode=3447240&is.mtime=1764323998
dat:?is.hash=sha256:cfa2d8b9f255b3b71efba7edf075332030a7f8b751f0cf7ffba90ac6cc54aced&is.size=26
exit 2
```

You still get what there is, but the first step isn't a device. The exit status 2 says that this chain is partial. The reasons are printed too. We threw them away here with `2>/dev/null`, and you shouldn't:

```console
$ unipath resolve --sysroot pc scratch/notes.txt 2>&1 >/dev/null | sed "s#$PWD#...#"
unipath: scratch/notes.txt: warn: mount .../scratch (tmpfs, source "tmpfs") is not backed by a block device
unipath: scratch/notes.txt: warn: file system type "tmpfs" is not in the registry
unipath: scratch/notes.txt: partial: the chain below does not start at a root
```

There are three statuses. 0 means that everything is there, 2 means that something is missing, and 1 is for errors, such as a file that doesn't exist. In a script, check for them.

*Why print half an address at all?* Because it's often good enough to go on with, and because you'd rather know. The rule is that unipath leaves out what it can't establish. It never fills in a guess.

Here's a case where the second part matters. A volume can be spread over two disks. A chain is a line and can't fork, so it can only follow one of them:

```console
$ mkdir pc/sys/devices/virtual/block/dm-1/slaves/sdb1
$ echo 8:17 > pc/sys/devices/virtual/block/dm-1/slaves/sdb1/dev
$ unipath resolve --sysroot pc -bl home/letter.txt; echo "exit $?"
unipath: home/letter.txt: warn: dm-1 spans 2 underlying devices; the chain follows only the first
unipath: home/letter.txt: partial: the chain below does not start at a root
nvme:?hint.model=Samsung%20SSD%20980&hint.serial=S64DNX0T123456
gpt:?id.guid=5e2a9a6c-1f08-4b7d-8c41-0d52aa77f19b&id.index=2
luks:?id.uuid=01234567-89ab-cdef-0123-456789abcdef
lvm:?id.name=laptop/home&id.uuid=AbCdEf-GhIj-KlMn-OpQr-StUv-WxYz-012345
ext4:/letter.txt?is.inode=3447219&is.mtime=1764323998
dat:?is.hash=sha256:5891b5b522d5df086d0ff0b110fbd9d21bb4fc7163af34d08286a2e846f6be03&is.size=6
exit 2
$ rm -r pc/sys/devices/virtual/block/dm-1/slaves/sdb1
```

Look closely at this one. The lines look complete. They begin at an SSD and end at the letter, and the sentence "does not start at a root" isn't quite true. But with this SSD alone you couldn't read the letter. The only signs of it are the warning and the exit status. If you store the line, store the status with it.

> **Rule.** Keep the exit status and the warnings with the unipath. A chain can't say of itself that something is missing.

## Servers

The folder `team` is on a file server. The address of such a file is the server's, and your computer doesn't occur in it:

```console
$ unipath resolve --sysroot pc -bl team/plan.txt
smb://Server/Projects/plan.txt?cred.user=ana&is.inode=3447237&is.mtime=1764323998
dat:?is.hash=sha256:f4b2ca0775bc35407aa126a8d6f50074dd62c9b1ada6b7a1536e20317ed5937a&is.size=19
```

That's a share on a Windows server, or on anything that speaks its language. For NFS, the usual thing between Unix machines, it's `nfs://`. If a login was used, its name is in `cred.user`. A password never is, even if Linux has it in its list.

## Files in files

A mounted disk image shows up like a disk, but behind it there's a file. unipath notices and follows it. You've seen the result in the first chapter: the chain goes down to `backup.img`, and from there it goes on with what's in it.

It works for an image that's in another image, up to eight deep. Since somebody could mount an image that contains itself, more or less, there has to be some number.

## Summary

`unipath resolve` finds the file system that a file is in, and the devices under it, down to one that has nothing under it. It writes down an address with every key it can find, and facts that you can check later. What it can't find it leaves out, with a warning and exit status 2.

The result is a line of text. The next chapter shows how to work with such lines without taking them apart by hand.

## Try it

1. Resolve a folder. What's missing compared to a file, and why? *(The last step. A folder has no bytes of its own that you could take a checksum of.)*
2. Make a link to the letter with `ln -s home/letter.txt link`, and resolve it with and without `-P`.
3. Remove `pc/run/udev/data/b259:2` and resolve the letter in `home`. Which step is gone, and what did unipath try instead? *(The partition. It tried to read the partition table from the disk, which this computer of files doesn't have.)*
