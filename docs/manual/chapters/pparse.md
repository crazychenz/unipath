# Into the file, with pparse

<!-- files from: computer -->

In 1977, Charles and Ray Eames made a film of nine minutes for IBM. It begins with a picnic by the lake in Chicago. The camera moves away, ten times farther every ten seconds, until the whole park is a dot, then the Earth, then our galaxy. Then it comes back to the picnic, and goes on in the other direction: into a hand, a cell, a molecule, an atom.

It's called *Powers of Ten*, and what makes it work is that it never cuts. You always know how you got there.

The last chapters went from a file outward, to the disk it's on. Now let's go in. The program for this is **pparse**, which reads model files and archives without running anything in them. It uses the same notation.

> **The question.** How do you name a single tensor in a packed model, get exactly its bytes, and write down an address that somebody else can check?

## From the file down

In `home/models` there's a compressed archive. Inside is a ZIP, in that a model, and in that a tensor called `bias`. This is its address, from the file on:

```console
$ pparse get 'home/models/delivery.tar.gz#dat+gzip:/#ns+tar:/release.zip#ns+zip:/model.safetensors#ns+safetensors:/bias'
tensor @3:140+8 = 40003([["name", "bias"], ["dtype", "F32"], ["shape", [2]], ["data_offsets", [12, 20]], ["nbytes", 8]])
```

Two numbers of 32 bits, eight bytes. pparse unpacked just what it needed on the way, and put nothing on the disk. With `--bytes` you get the bytes themselves:

```console
$ pparse get 'home/models/delivery.tar.gz#dat+gzip:/#ns+tar:/release.zip#ns+zip:/model.safetensors#ns+safetensors:/bias' --bytes | xxd
00000000: 0000 003f 0000 80be                      ...?....
```

You can stop after any step and take what's there. Up to `ns+tar:/release.zip`, it would have been the ZIP.

## Three ways to point

In a model, there's more than one way to say what you mean. They're good for different things.

**By name**, if the format has names. This is the best way whenever it's possible, since it keeps working if the file is packed differently:

```console
$ pparse get 'home/models/bias.safetensors#ns+safetensors:/bias'
tensor @1:140+8 = 40003([["name", "bias"], ["dtype", "F32"], ["shape", [2]], ["data_offsets", [12, 20]], ["nbytes", 8]])
```

**By position in the bytes**, with `dat+slice`. It takes a start and a length, and doesn't care about the format at all. So it also works for a file that no program understands:

```console
$ pparse get 'home/models/bias.safetensors#dat+slice:/?offset=140&length=8' --bytes | xxd
00000000: 0000 003f 0000 80be                      ...?....
$ pparse get 'home/models/bias.safetensors#dat+slice:/?offset=140&length=80' --bytes
pparse: dat+slice:/?offset=140&length=80: the slice reaches past the end: there are 148 bytes
```

These are the same eight bytes as before. The second command asks for more than there is, and gets an error. A shorter answer would have been a wrong answer.

**By position in the tree**, with `ns+pparse`. Everything that pparse finds becomes a node in a tree, and nodes can be counted. This is node 1 below the root, where counting begins at 0:

```console
$ pparse get 'home/models/bias.safetensors#ns+pparse:/1?id.parser=safetensors&id.pversion=0.2.0'
tensor @1:128+12 = 40003([["name", "weight"], ["dtype", "F32"], ["shape", [3]], ["data_offsets", [0, 12]], ["nbytes", 12]])
```

That way you can point to things that have no name, like the third value in a list. But the numbers are only right for one parser, in one version. The next version might find one node more. That's why both are part of the address, with the prefix `id.`. Ask with another version, and you get no answer instead of the wrong node:

```console
$ pparse get 'home/models/bias.safetensors#ns+pparse:/1?id.parser=safetensors&id.pversion=0.1.0'
pparse: ns+pparse:/1?id.parser=safetensors&id.pversion=0.1.0: there is no plugin safetensors of version 0.1.0
```

| Way | Survives a repacked file | Survives a new version of pparse | Works for unknown formats |
| --- | --- | --- | --- |
| `ns+safetensors:/bias` | yes | yes | no |
| `dat+slice:/?offset=140&length=8` | no | yes | yes |
| `ns+pparse:/1?...` | maybe | no | no |

> **Rule.** Point by name if there is one. Point by offset if there isn't. Point by node only for as long as you're in the same session.

## Models in several files

Large models come in several files, with an index that says which tensor is in which. You can address the tensor through the index:

```console
$ pparse get 'home/models/big.safetensors.index.json#ns+safetensors-index:/layer.1'
tensor @2:72+12 = 40003([["name", "layer.1"], ["dtype", "F32"], ["shape", [3]], ["data_offsets", [0, 12]], ["nbytes", 12]])
$ pparse get 'home/models/big.safetensors.index.json#ns+safetensors-index:/layer.1?id.shard=big-00001-of-00002.safetensors'
pparse: ns+safetensors-index:/layer.1?id.shard=big-00001-of-00002.safetensors: none of the 1 named "layer.1" fits the id. keys
```

The first one finds the right file by itself. In the second, somebody claims that `layer.1` is in the first file, and it isn't. `id.shard` is a key with a file name in it. Since that file is something with an address of its own, unipath calls such a key a **reference**.

## The whole way

Now put the two halves together. `unipath` knows the way from the disk to the file, and `pparse` the way from there:

<figure>

![unipath covers the way from the device to the file, pparse the way from the file to the tensor](../diagrams/unipath-handover.svg)

<figcaption>The two programs meet at the file. The step in the middle carries its checksum.</figcaption>
</figure>

A few lines of Python join them:

```python
# address.py
"""Prints the whole address of something in a file. Usage: address.py FILE STEPS"""
import sys

from thirdparty.unipath import ResolveOptions, parse_chain, resolve_path

file, inside = sys.argv[1:]
found = resolve_path(file, ResolveOptions(sysroot="pc"))
if found.partial:
    sys.exit("no complete address: " + "; ".join(d.msg for d in found.diags))
print(found.chain + parse_chain(inside))
```

```console
$ python3 address.py home/models/delivery.tar.gz 'dat+gzip:/#ns+tar:/release.zip#ns+zip:/model.safetensors#ns+safetensors:/bias' | tr '#' '\n'
dev+nvme:/?hint.model=Samsung%20SSD%20980&hint.serial=S64DNX0T123456
dev+gpt:/?id.guid=5e2a9a6c-1f08-4b7d-8c41-0d52aa77f19b&id.index=2
dev+luks:/?id.uuid=01234567-89ab-cdef-0123-456789abcdef
dev+lvm:/?id.name=laptop/home&id.uuid=AbCdEf-GhIj-KlMn-OpQr-StUv-WxYz-012345
ns+ext4:/models/delivery.tar.gz?is.inode=3450412&is.mtime=1764323998
dat:/?is.hash=sha256:::33e4c37bcb5cb5364629b7980fd4d9ee026d66e44f9792034568e234dd6a7284&is.size=303
dat+gzip:/
ns+tar:/release.zip
ns+zip:/model.safetensors
ns+safetensors:/bias
```

Ten steps, from an SSD with a serial number to two numbers in a neural network. In the middle is the `dat:/` step with the size and checksum of the archive. It's the most useful step of all for whoever gets this address, because it answers the question "do I have the right file?" before they look any further.

*Can pparse follow all of it?* No. It doesn't read disks, and it says so:

```console
$ pparse get 'dev+nvme:/#ns+ext4:/letter.txt'
pparse: dev+nvme:/: pparse opens file:, dat+CODEC: and ns+FORMAT: parts, not dev+nvme:
```

pparse begins at a file, as `file:/data/model.bin`, or simply as you'd type the name. The steps before that are for the person who has to find the file.

## Checking on the way

But you can keep the checksum. Put the `dat:/` step first after the file, and pparse compares before it goes on:

```console
$ pparse get 'home/models/delivery.tar.gz#dat:/?is.size=303&is.hash=crc32:00000000#dat+gzip:/#ns+tar:/release.zip' --bytes | wc -c
pparse: dat:/?is.size=303&is.hash=crc32:00000000: is.hash does not match: the crc32 is 8cd997f8
0
```

Zero bytes came out. The checksum was made up, so this isn't the file that the address speaks of. In a script that's worth a lot. If somebody replaces the model behind your back, you'll get an error, and not a result for another model.

pparse can check `is.size`, and `is.hash` with `sha256` and `crc32`. If there are other facts in the address, it tells you that it didn't look at them.

## Making addresses for others

Writing such addresses by hand is tedious and error-prone. If you have a program that goes through a model, let it print them:

```python
# tensors.py
"""Prints a unipath for each tensor of a Safetensors file. Usage: tensors.py FILE"""
import json
import struct
import sys
from pathlib import Path

from thirdparty.unipath import Chain, native, ns

path = Path(sys.argv[1]).resolve()
with path.open("rb") as f:
    length, = struct.unpack("<Q", f.read(8))
    header = json.loads(f.read(length))
file = Chain.of(native("file", path="/" + path.name))  # a short path, for the page
for name in header:
    if name != "__metadata__":
        print(file + ns("safetensors", "/" + name))
```

```console
$ python3 tensors.py home/models/bias.safetensors
file:/bias.safetensors#ns+safetensors:/weight
file:/bias.safetensors#ns+safetensors:/bias
```

`ns` takes care of odd characters in tensor names, and model files contain some very odd names. yannt understands these addresses too. So a tool that looks for suspicious layers can write its results as unipaths, and the next tool can take them from there:

```console
$ yannt 'home/models/delivery.tar.gz#dat+gzip:/#ns+tar:/release.zip#ns+zip:/model.safetensors#ns+safetensors:/' --want mlmodel:tensors --format table
NAME    TYPE  SHAPE  PARAMETERS  ROLE
weight  F32   [3]             3  stored
bias    F32   [2]             2  stored

2 tensors, 2 with data: 5 parameters, 20 bytes
```

## Where pparse is stricter

pparse follows unipaths, while the `unipath` package writes and reads them. They differ in a few places, and it's good to know which:

| | the grammar | pparse |
| --- | --- | --- |
| beginning | a device, a remote place, `file:`, an anchor | a file: `file:`, or its name as you'd type it |
| brief form | allowed | refused: write `dat+gzip:/`, not `gzip:` |
| an `id.` key it doesn't know | makes it another thing | compared with what the format says of the object; no match is an error |
| `is.` keys | facts for a comparison | checks: a mismatch stops it |

## Summary

pparse goes on where `unipath resolve` stops. You can point into a file by name, by offset or by node, in this order of preference. A `dat:/` step with a checksum makes sure that everybody is talking about the same file. And since both programs write addresses in the same way, you can join the halves and have the whole way from the disk to the tensor.

You have all the pieces now. The next chapter is a collection of things to do with them.

## Try it

1. Get the first three numbers of the model, which belong to `weight`, by offset. *(They begin at 128, and take 12 bytes: `dat+slice:/?offset=128&length=12`.)*
2. Write the address of the ZIP itself, inside of the tar, with a check of its size. *(It has 229 bytes: `...#ns+tar:/release.zip#dat:/?is.size=229`.)*
3. Which of the three ways would you use for a bug report about a broken file, and why? *(By offset. A broken file may have no names, and you want the reader to see the same bytes.)*
