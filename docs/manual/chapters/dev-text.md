# Names from strangers

<!-- files from: computer -->

In April 1996, a man in Scunthorpe, a town in the north of England, wanted to become a customer of America Online. The form wouldn't take his address. A filter was looking for indecent words, and it had found one inside of the name of his town.

The filter wasn't stupid. It was looking for a pattern in the wrong place: in a name, where any sequence of letters can turn up, and none of them means anything. The town of Penistone had the same trouble.

A unipath is full of names that nobody asked us about: files, tensors, disk labels. In between are a few characters that do mean something. The code that keeps the two apart is only about three hundred lines long. It's also the code in which most programs of this kind have had their worst bugs.

> **The question.** A name can contain anything. How do you write it into a notation that has special characters, and get exactly the same name out again?

## First cut, then decode

Reading a step is a series of cuts. Their order is the whole secret:

<figure>

![The order in which a unipath is cut and decoded](../diagrams/unipath-text.svg)

<figcaption>Cut at the special characters first. Decode the percent signs last, in each piece on its own.</figcaption>
</figure>

*What happens in the other order?* Say that you decode first, because it seems tidy to get it out of the way. Then `%23` turns into `#`, and the next cut takes it for the end of the step. A file name has become a command. In web servers, this kind of mistake has let strangers read files outside of the folder they were meant to see.

In `parse.py`, `_decode` is called for each name, each key and each value, after the last cut. It's never called for a whole step. If you ever find it further up, that's a bug.

Keys that begin with `~` or a prefix are recognized after decoding. That's right, as `%69s.size` is just another spelling of `is.size`. If it weren't treated the same, somebody could smuggle in a key that one program sees and another one doesn't.

## Names are bytes

On Linux, a file name is a row of bytes. Any byte is allowed, except for `/` and zero. Most names are UTF-8 text these days, but nothing guarantees it. A disk from 2003 will have names in the encoding of that time:

```console
$ python3 odd.py
b'caf\xe9.txt'     ns+ext4:/caf%E9.txt          True
b'caf\xc3\xa9.txt' ns+ext4:/caf%C3%A9.txt       True
b'100%41.txt'      ns+ext4:/100%2541.txt        True
b"it's.txt"        ns+ext4:/it%27s.txt          True
b'two\nlines'      ns+ext4:/two%0Alines         True
```

The first two are both `café.txt` to a person. To a file system they're two different names, and both can be in one folder. Look at the third one as well. The name is really `100%41.txt`. Its percent sign has to be encoded itself, or reading it back would turn `%41` into an `A`.

The script writes each name into a unipath, reads it back and compares. That's the most useful test for any code that writes text: does it come out again as it went in?

Each language needs its own way to deal with such names:

| | How a name is kept | Because |
| --- | --- | --- |
| Go | as a string | strings in Go may hold any bytes |
| Rust | as a list of bytes, `Vec<u8>` | strings in Rust must be UTF-8 |
| Python | as a string, with odd bytes marked | that's what Python does with file names itself |

The Python way is called `surrogateescape`. A byte that isn't valid text is replaced by a character that can't occur in text, and turned back later. It works well, as long as the name goes back through the same door. If you print such a name directly, you get an error. That's one more reason to write names only through `encode.py`.

## What's encoded, and what isn't

Letters, digits and `-._~` always stay. `/` and `:` stay in a path. Everything else depends on the place, and each place has its own list in `encode.py`.

Two decisions deserve a remark:

- **`'` is always encoded**, though web addresses don't ask for it. So you can put any canonical unipath in single quotes in a shell, and it's safe. If you couldn't rely on that, a file name could end the quotes and start a command.
- **There's only one right spelling.** `%2f`, `%2F` and `/` all mean the same byte in a name. When unipath writes, it always writes `/`. A program that compares unipaths as text needs that, or it would find differences that aren't there.

```console
$ python3 -c "from thirdparty.unipath import parse_chain; print(parse_chain('ns+zip:/%61%2fb%7e?is.size=1&is.hash=crc32:0a1b2c3d&x=2&w=1'))"
ns+zip:/a/b~?x=2&w=1&is.hash=crc32:::0a1b2c3d&is.size=1
```

Look at the keys. The two `is.` keys have been sorted. The other two, `x` and `w`, belong to somebody else and stay where they were, since we can't know whether their order means something.

## Text that isn't a unipath

A parser also decides what it won't accept. Each of these is refused, with a reason:

```console
$ python3 refuse.py 'ns+tar:/a%4' 'ns+tar:/a%zz' 'ns+tar:/a?' 'ns+tar:/a?is.size' 'ns+tar:a' 'ns+s3:/x' ''
'ns+tar:/a%4'        truncated escape at 1
'ns+tar:/a%zz'       bad escape at 1
'ns+tar:/a?'         empty query item
'ns+tar:/a?is.size'  filter 'is.size' needs a value
'ns+tar:a'           the path must start with '/'
'ns+s3:/x'           native scheme 's3' is written without 'ns+'
''                   empty chain
```

It would be friendlier to take `%zz` for a percent sign and two letters. Many programs do. But then two programs that are friendly in different ways read two different names from the same line, and somebody who knows both can hide something in between.

> **Rule.** Be exact in what you write, and just as exact in what you accept. Whatever you repair silently, the next program will repair differently.

## What it guards against

| Danger | Guard | In `parse.py` or `encode.py` |
| --- | --- | --- |
| a `#` or `?` in a name | cut first, decode afterward | `parse_chain`, `parse_element` |
| a name that isn't text | bytes in, the same bytes out | `to_bytes`, `from_bytes` |
| a quote that ends the shell's quotes | `'` isn't in any list | `PATH`, `QUERY`, `AUTHORITY` |
| a foreign key that looks like ours | `~` in front, exactly one removed | `_parse_query`, `_escape_native_key` in `render.py` |
| two spellings of one thing | one way to write each | `encode`, the sorting in `render.py` |
| a prefix without a key, `is.=3` | refused | `Filter` in `model.py` |

What isn't guarded is the length. A unipath of 100 MB is read like any other, and takes the memory that it takes. If you accept them from strangers, check the length before you call the parser.

## Summary

Cut at `#`, `?`, `&` and `=` first, in this order, and decode each piece at the end. Keep names as bytes, or in something that can give back the same bytes. Write everything in one way only, and refuse what's malformed. The test for all of it is one round trip.

## Try it

1. What is `ns+zip:/a%2523b`? *(The entry `a%23b`. It's decoded once, not twice.)*
2. Is `ns+zip:/a%00b` accepted? Should it be? *(It is. A ZIP can contain such a name, and a tool for looking into archives has to be able to say so.)*
3. Write a loop that makes a thousand random names from random bytes, puts each through `ns("tar", "/" + name)` and `parse_element`, and compares.
