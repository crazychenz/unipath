# Where it is, and how you'd know

<!-- files from: computer -->
<!-- files from: reading -->

In 1556, a man called Martin Guerre walked back into the French village he had left eight years before. He knew people's names. He knew things that only Martin could know. His wife took him in, and they had children together. Only his uncle had doubts, and four years later the question was before a court: is this Martin Guerre?

Witnesses came by the dozen. Many said yes, many said no, and others couldn't tell. The judges were inclined to believe him. Then a man with a wooden leg came into the room, and said that *he* was Martin Guerre.

What the judges had been weighing was never one question, but two. Who is meant by "Martin Guerre"? And what speaks for or against this man being him? A name can't answer the second question, and evidence can't answer the first.

> **The question.** A unipath says where something is, and also what it looked like. If two unipaths differ a little, are they about the same thing?

## Four kinds of keys

The keys after the question mark have a short prefix, and the prefix says what a key is for:

| Prefix | Says | Example | If it differs |
| --- | --- | --- | --- |
| `id.` | which one is meant | `id.index=2`: the second partition | it's another thing |
| `is.` | what was found there | `is.size=6`: six bytes long | something has changed |
| `hint.` | what usually goes with it | `hint.serial=AA0001`: the serial number the stick reports | think about it |
| `cred.` | which login was used | `cred.user=ana` | nothing |

The first kind belongs to the address. Without `id.index=2`, you wouldn't know which partition to open. The other three describe, and you could leave them all out and still get there.

*Isn't a serial number the best identification there is?* You'd think so. But a serial number is only what a device says about itself, and plenty of cheap USB sticks all say the same. The label of a disk is copied with the disk, if you clone it. So these are hints. They can support a claim, and never settle it.

A program that searches a disk for lost files has the same problem with its own findings. It may have found a ZIP archive because the record at its end added up, or only because two letters looked right. So it can say how it knows:

```text
file:///disk.img#dat+slice:/?length=348&offset=1000#ns+zip:/?hint.by=end-record,directory
```

`hint.by` names the evidence. If the end was only claimed by a header, there's a `hint.end=claimed` too. The version of the format is another matter. `is.variant=protocol-4` on a pickle can be read off the bytes by anybody, so it's a fact and gets an `is.`. The README of unipath lists these keys.

The checksum in `is.hash` is different again. It settles very well whether two contents are equal, and says nothing about which copy you're holding. The three letters of the first chapter all have the same one.

## Comparing

With this, two unipaths can be compared in a sensible way. First the address: the drivers, the paths, the `id.` keys. If those differ, you're looking at two different things, whatever else may agree. If they're equal, the `is.` keys have their say. There are five possible outcomes:

| Outcome | When |
| --- | --- |
| different | the addresses differ |
| same | the addresses are equal, and there's nothing else to compare |
| corroborated | the addresses are equal, and so are the facts |
| conflict | the addresses are equal, but the facts aren't |
| unknown | one names the thing by one key and the other by another, so nobody can tell |

<figure>

![How two unipaths are compared: first the address, then the facts](../diagrams/unipath-keys.svg)

<figcaption>Addresses decide whether it's the same thing. Facts only decide how sure you can be, or what has changed.</figcaption>
</figure>

These rules are part of the grammar. The unipath package doesn't have a function for them yet, but a short script does it for simple cases:

```python
# compare.py
...
def address(step):
    return step.type, step.driver, step.authority, step.name, step.native_keys


def compare(one, other):
    if len(one) != len(other):
        return "different"
    agree, disagree, open_question = [], [], False
    for a, b in zip(one, other):
        if address(a) != address(b):
            return "different"
        ids, other_ids = keys(a, "id."), keys(b, "id.")
        shared = ids.keys() & other_ids.keys()
        if shared and all(ids[k] != other_ids[k] for k in shared):
            return "different"
        open_question |= bool(ids or other_ids) and not shared
        facts, other_facts = keys(a, "is."), keys(b, "is.")
        for k in sorted(facts.keys() & other_facts.keys()):
            (agree if facts[k] == other_facts[k] else disagree).append(k)
    if open_question:
        return "unknown"
    if disagree:
        return "conflict: " + ", ".join(disagree)
    return "corroborated: " + ", ".join(agree) if agree else "same"
...
```

The helper `keys` picks the keys with one prefix. Everything else is a loop over the steps of both chains. Let's give it something to do. On Monday we write down where the letter is. On Tuesday we look again:

```console
$ unipath resolve --sysroot pc home/letter.txt > monday.txt
$ unipath resolve --sysroot pc home/letter.txt > tuesday.txt
$ python3 compare.py monday.txt tuesday.txt
corroborated: is.inode, is.mtime, is.hash, is.size
```

The same address, and four facts that agree. Then somebody edits the letter:

```console
$ echo "goodbye" > home/letter.txt
$ unipath resolve --sysroot pc home/letter.txt > wednesday.txt
$ python3 compare.py monday.txt wednesday.txt
conflict: is.mtime, is.hash, is.size
```

It's still the same file, and it has other contents now. Those are two separate findings, and a tool that only compared strings would have mixed them up. "Something is different" is all it could have told you.

And the letter on the stick, with the same contents as Monday's?

```console
$ unipath resolve --sysroot pc stick/letter.txt > stick.txt
$ python3 compare.py monday.txt stick.txt
different
```

Different. That's right as well: it's another letter, that happens to say the same. If you want to know about the *contents*, compare the last steps only. You'll see that in the chapter on recipes.

## When you can't tell

The fifth outcome deserves a look, because it's the honest one. A logical volume has a name that people give it, and a long unique ID. Suppose that one unipath has the name and another has the ID:

```console
$ echo 'dev+nvme:/#dev+lvm:/?id.name=laptop/home#ns+ext4:/letter.txt' > by-name.txt
$ echo 'dev+nvme:/#dev+lvm:/?id.uuid=AbCdEf-GhIj-KlMn-OpQr-StUv-WxYz-012345#ns+ext4:/letter.txt' > by-id.txt
$ python3 compare.py by-name.txt by-id.txt
unknown
```

Maybe it's the same volume and maybe not, and the two lines don't contain the answer. Somebody would have to look at the disk. The keys of such a group are called **alternate keys**. When unipath looks at a disk itself, it writes down all that it can find, so that whoever comes later with just one of them has a match.

## Keys that belong to somebody else

A web address may have keys of its own, and nobody asked the website to stay away from our prefixes. So there's a way to say "this one isn't ours", which is a `~` in front:

```console
$ python3 parts.py 'https://example.com/get?rev=7&~id.token=abc&is.size=48211'
ns   https        name='get'
       rev = 7
       id.token = abc
       is.size = 48211
```

The `~` is gone, since it did its work: this `id.token` is the website's. (`parts.py` is the script from the last chapter. It prints native keys first.)

Any key without one of the four prefixes belongs to the website too, and it counts as part of the address. That's a careful choice. Suppose a program meets a key it doesn't know. If it took that for a remark and ignored it, two different things could look the same. As it is, the worst that can happen is that two spellings of the same thing look different. The first mistake makes you miss something. The second only makes you look twice.

> **Rule.** If you aren't sure whether two things are the same, treat them as different, and say that you aren't sure.

## Not a place for secrets

`cred.user=ana` says that a login was needed and whose it was. There's no key for a password, and that's not an oversight. Unipaths are made to be written into reports, databases and mails.

But unipath can't protect you from everything. Some web addresses contain a secret themselves, for example a link that lets anybody download a file for an hour. To unipath that's a key of the website like any other, and it will be copied faithfully. If you put such a link in a report, the secret is in the report.

## Summary

`id.` keys are part of the address. `is.` keys are facts that can be checked, `hint.` keys are clues, and `cred.` keys say which login was used. Two unipaths are compared by address first, and by facts second, so that "another file" and "the same file, changed" are different answers.

You've now seen all of the notation. Whether it's a good one is another question, and the next chapter gives the reasons.

## Try it

1. Change only the date of the letter, with `touch home/letter.txt`. What does `compare.py` say? *(A conflict in `is.mtime`. The checksum agrees, so you know that it's harmless.)*
2. The court's evidence: which kind of key would you use for a scar, a signature, a wooden leg?
3. Why is the inode number an `is.` key and not an `id.` key? *(The path already says which file is meant. A file that was saved by an editor often gets a new inode number, and it's still the file you mean.)*
