# Reading a unipath

<!-- files from: computer -->

Before 1753, a plant's name was a description. Catnip's was *Nepeta floribus interrupte spicatis pedunculatis*: the Nepeta with flowers in a stalked, interrupted spike. It told you exactly what to look for. It was also hopeless as a name, since every new species could make it necessary to describe the old ones more closely.

That year, Carl Linnaeus published a catalog of plants, and gave each a second name beside the long one, of just two words. Catnip was *Nepeta cataria*. The first word said which group it belongs to, the second which one of the group it is. The description was still there for whoever needed it. But the name had a form, and people have used that form ever since.

A unipath has both in it: a short name for each step, and a description to go with it. Once you see which is which, the long lines get short.

> **The question.** What do the pieces of a unipath mean, and which of them can you ignore?

## One step

Here's a step from the last chapter, in full:

```text
ns+ext4:/letter.txt?is.inode=1310725&is.mtime=1764323998
```

It's written like a web address, and that's on purpose, since you know how to read those:

<figure>

![One step taken apart: type, driver, path and query](../diagrams/unipath-anatomy.svg)

<figcaption>One step. The colon ends the first part, the question mark ends the second.</figcaption>
</figure>

- **The type**, before the plus sign, says what sort of thing this step gives you. There are three, and we'll get to them in a moment.
- **The driver**, after the plus sign, says what kind it is exactly: `ext4` is a file system, `gzip` a compression, `gpt` a partition table.
- **The path** says which thing you want from it.
- **The keys**, after the question mark, say more about it. They're pairs, joined with `&`.

A small script prints the pieces of any unipath:

```python
# parts.py
"""Takes unipaths apart, and prints each step's type, driver, name and keys."""
import sys

from thirdparty.unipath import parse_chain

for text in sys.argv[1:]:
    for step in parse_chain(text):
        print("%-4s %-12s name=%r" % (step.type.value, step.driver or "-", step.name))
        for key in step.native_keys + step.filters:
            print("       %s = %s" % (key.key, key.value))
```

```console
$ python3 parts.py 'dev+nvme:/#dev+gpt:/?id.index=2#ns+ext4:/letter.txt?is.inode=1310725#dat:/?is.size=6'
dev  nvme         name=''
dev  gpt          name=''
       id.index = 2
ns   ext4         name='letter.txt'
       is.inode = 1310725
dat  -            name=''
       is.size = 6
```

Four steps, and each has a type, a driver, and a name that may be empty. The last has no driver. We'll see why.

## Three types

Whatever is stored on a computer, it's one of three things to a unipath:

| Type | What it is | Examples |
| --- | --- | --- |
| `dev` | A **device**: something with numbered blocks, like a disk. | an SSD, a partition, an unlocked encrypted disk |
| `dat` | **Data**: bytes from a first to a last. | what's in a file, an unpacked `.gz` |
| `ns` | A **namespace**: names, and something behind each. | a file system, a ZIP, a tar, a model with named tensors |

The type tells you what can come next. Out of a namespace you take one thing by its name, and what you get is data. That's why a namespace in the middle of a chain always has a path, as in `ns+tar:/release.zip`. Data has no names in it, so the path of a `dat` step is empty, and is written `/`. A device has none either. Which partition you mean is said by a key.

The plain `dat:/` without a driver does nothing. It's a place to write something down about the bytes you've arrived at, such as their size.

*Why isn't there a step for "open the file"?* Because naming it is enough. `ns+ext4:/letter.txt` stands for the file's contents, and the next step works on those.

## The path is a name, to the letter

The first `/` belongs to the notation. What comes after it is the name, and nothing is done to it:

```console
$ python3 parts.py 'ns+tar:/etc/passwd' 'ns+tar://etc/passwd' 'ns+tar:/./etc/passwd'
ns   tar          name='etc/passwd'
ns   tar          name='/etc/passwd'
ns   tar          name='./etc/passwd'
```

On a file system, these three would be the same file, and a web browser would tidy them up for you. In a tar they're three different entries, and an archive can have all of them. If the notation cleaned up names, you couldn't say which one you mean. There would be a place to hide something, too, and people who hide things in archives know about such places.

Characters that have a meaning in the notation are written as `%` and two hex digits, as in web addresses. This is from a file with an unusually unhelpful name:

```console
$ unipath resolve --sysroot pc 'home/why? 100% #1.txt' | tr '#' '\n' | grep ext4 | cut -d'?' -f1
ns+ext4:/why%3F%20100%25%20%231.txt
```

`%3F` is a question mark, `%25` a percent sign, `%20` a space and `%23` a `#`. Because a `#` in a name is always written like that, a bare one can only mean the start of the next step. You can take a unipath apart at every `#` without looking at anything else.

## Two ways to write the same

By default, unipath prints the **canonical** form. It has everything in it and there's just one way to write it, so two programs that mean the same thing will print the same characters. For people there's the **brief** form:

```console
$ unipath resolve --sysroot pc --lines stick/letter.txt
dev+usb:/?hint.model=Flash%20Disk&hint.serial=AA0001
dev+mbr:/?hint.signature=0a1b2c3d&id.index=1
ns+vfat:/letter.txt?is.inode=3447376&is.mtime=1764237598
dat:/?is.hash=sha256:::5891b5b522d5df086d0ff0b110fbd9d21bb4fc7163af34d08286a2e846f6be03&is.size=6
$ unipath resolve --sysroot pc --lines --brief stick/letter.txt
usb:?hint.model=Flash%20Disk&hint.serial=AA0001
mbr:?hint.signature=0a1b2c3d&id.index=1
vfat:/letter.txt?is.inode=3447376&is.mtime=1764237598
dat:?is.hash=sha256:5891b5b522d5df086d0ff0b110fbd9d21bb4fc7163af34d08286a2e846f6be03&is.size=6
```

`dev+usb:/` is now `usb:`. An empty path is left out, and so is the type if the driver only comes in one. The empty fields in `sha256:::` are gone. They stood for "all of it, from the start".

Store the canonical form. Use the brief one on the screen, and when you type.

And if a long line with `#` in it is a nuisance, you can always keep a chain as a list of steps. A JSON array of strings is as good as one string, and so are several arguments on a command line. In a shell, put quotes around a unipath in either case. An unquoted `&` or `?` means something else there.

## Steps that aren't from here

Some things already have an address. A bucket at Amazon has one that begins with `s3://`, a web page has one with `https://`. A unipath takes them as they are, as its first step:

```console
$ python3 parts.py 'https://example.com/get?file=a.zip&rev=7&is.size=48211#ns+zip:/b.txt'
ns   https        name='get'
       file = a.zip
       rev = 7
       is.size = 48211
ns   zip          name='b.txt'
```

These are called **native** schemes. They have no `ns+` in front, and they keep their own keys, in their own order. `file` and `rev` belong to the website, which may care about the order. `is.size` was added by whoever wrote the unipath. The next chapter is about how to tell the two apart.

> **Rule.** In a unipath, `#` separates steps, `:` ends the kind, `?` begins the keys. A name may contain anything, because everything special in it is spelled with `%`.

## Summary

A unipath is steps joined with `#`. Each step has a type, a driver, a path and keys. The type is one of `dev`, `dat` and `ns`, for blocks, bytes and names. The path is a name, taken literally. The canonical form is for storing and comparing, the brief form for reading and typing.

The keys were only touched on here. There are four kinds, and the difference between them is what makes a unipath more than a long file name.

## Try it

1. What does `ns+ntfs:/Users/a/doc.txt:Zone.Identifier` name? *(A second stream of the file `doc.txt` on a Windows disk. The part after the last colon is how NTFS itself writes that, so it's in the path.)*
2. Take the brief form of a unipath from your computer apart with `parts.py`. Does it give the same as the canonical form?
3. Why is `dat+gzip:/release.zip` wrong? *(A gzip has no names to choose from. It's `dat+gzip:/#ns+tar:/release.zip`, if there's a tar in it.)*
