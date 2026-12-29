# Unipaths in a program

<!-- files from: computer -->

There's a comic by Randall Munroe, from 2007, in which a school calls a mother. They've lost this year's student records. Did she really name her son `Robert'); DROP TABLE Students;--`? Yes, she says. Little Bobby Tables, we call him.

Programmers laugh, and then they go and check their own code. The school's program had put a name into a sentence for its database, and the database couldn't see where the name ended. Any notation has this problem as soon as it contains names that somebody else picked. File names are picked by other people all day long.

> **The question.** How do you make unipaths in a program, read them, and check them, without ever gluing strings together?

## Building one

The package is called `thirdparty.unipath`. It has one function for each type of step, and a `Chain` to put them in:

```python
# plan.py
"""Builds one unipath out of pieces, and looks at it from several sides."""
from thirdparty.unipath import Chain, Form, dat, dev, ns

disk = Chain.of(dev("usb", hint_serial="AA0001"), dev("mbr", id_index=1))
letter = disk + ns("vfat", "/letter.txt") + dat(is_size=6)

print(letter)
print(letter.render(Form.BRIEF))
print(letter.dumps_json_list())
print(letter[-2].name, letter[-1].filter("is.size"))
```

```console
$ python3 plan.py
dev+usb:/?hint.serial=AA0001#dev+mbr:/?id.index=1#ns+vfat:/letter.txt#dat:/?is.size=6
usb:?hint.serial=AA0001#mbr:?id.index=1#vfat:/letter.txt#dat:?is.size=6
["usb:?hint.serial=AA0001", "mbr:?id.index=1", "vfat:/letter.txt", "dat:?is.size=6"]
letter.txt 6
```

The keys are ordinary arguments. `is_size=6` becomes `is.size=6`, and `hint_serial` becomes `hint.serial`. An argument that has none of the four prefixes is an error, so a typing mistake doesn't end up in an address.

A chain never changes. Adding a step gives you a new one, and the old one stays as it was. You can keep `disk`, and use it for a hundred files.

## Why not just glue?

Here's a file name with bad intentions, or perhaps only with a strange history:

```python
# names.py
"""Two ways to put a name into a unipath. Only one of them is right."""
from thirdparty.unipath import Chain, native, ns, parse_chain

name = "report.zip#ns+zip:/letter.txt"  # a file name, picked by somebody else

glued = "file:/data/" + name
built = str(Chain.of(native("file", path="/data/" + name)))
for text in (glued, built):
    print(text)
    print("   steps:", len(parse_chain(text)))
```

```console
$ python3 names.py
file:/data/report.zip#ns+zip:/letter.txt
   steps: 2
file:/data/report.zip%23ns+zip:/letter.txt
   steps: 1
```

It's one file. In the glued version it has become two steps, and whoever follows them will look for an archive called `report.zip`, and take something out of it. The built version has one step, with the odd name in it, and the `#` is written as `%23`.

> **Rule.** Text goes into a unipath through a function, and comes out of it through a function. A `+` between strings is a bug that hasn't happened yet.

## Reading one

`parse_chain` takes a unipath in either form, and `parse_elements` takes a list of steps. You get back the same objects that you would have built, and all names are readable text again. Nothing in there is still encoded.

One surprise: reading a brief unipath with a driver that the package doesn't know is an error. The reason is `ns+rar:/a` against `rar:/a`. With the type in front, the program doesn't have to know what a RAR is. Without it, it does. This is one more reason to store the canonical form.

## Checking one

Reading a unipath only tells you that it's written correctly. Whether the steps fit together is a second question, and `validate` answers it:

```python
# check.py
"""Prints what is wrong with each unipath."""
import sys

from thirdparty.unipath import ParseError, parse_chain

for text in sys.argv[1:]:
    print(text)
    try:
        problems = parse_chain(text).validate()
    except ParseError as error:
        print("   can't be read:", error.message)
        continue
    for p in problems:
        print("   step %d, %s: %s" % (p.index + 1, p.severity, p.message))
    if not problems:
        print("   fine")
```

```console
$ python3 check.py 'dev+usb:/#dev+mbr:/?id.index=1#ns+vfat:/letter.txt' 'ns+vfat:/letter.txt' 'dev+usb:/#ns+vfat:/#dat:/' 'file:/a#dat+slice:/?offset=4' 'file:/a#ns+rar:/b' 'usb'
dev+usb:/#dev+mbr:/?id.index=1#ns+vfat:/letter.txt
   fine
ns+vfat:/letter.txt
   step 1, error: a chain must start at a root device, a remote namespace or an anchor
dev+usb:/#ns+vfat:/#dat:/
   step 2, error: an ns element in the middle needs a non-root path to select data
file:/a#dat+slice:/?offset=4
   step 2, error: dat+slice takes exactly the keys offset and length
file:/a#ns+rar:/b
   step 2, info: driver 'rar' is not registered; its transitions are not checked
usb
   can't be read: not an element: expected scheme:...
```

The second has no beginning. The third has a file system in the middle, and doesn't say which file. In the fourth, a range of bytes has no length. The fifth is allowed, with a remark that nobody checked the RAR step, since that driver isn't registered. The last isn't a unipath at all.

Nothing checks a chain behind your back. `resolve` has to be able to give you half a chain, so checking is up to you. If you want to stop at the first problem, call `require_valid()`, which raises an error.

## Asking about a file

What `unipath resolve` does on the command line, `resolve_path` does in a program:

```python
# ask.py
"""Resolves paths, and prints the first step and the trouble there was."""
import sys

from thirdparty.unipath import ResolveOptions, resolve_path

options = ResolveOptions(no_hash=True, sysroot="pc")
for path in sys.argv[1:]:
    result = resolve_path(path, options)
    warnings = [d for d in result.diags if d.level == "warn"]
    print(path, "begins at", result.chain[0].driver,
          "- partial:", result.partial, "- warnings:", len(warnings))
```

```console
$ python3 ask.py stick/letter.txt scratch/notes.txt
stick/letter.txt begins at usb - partial: False - warnings: 0
scratch/notes.txt begins at tmpfs - partial: True - warnings: 2
```

`partial` and `diags` are the exit status and the warnings of the last chapter. Here too, they're easy to overlook.

## Teaching it a new driver

If you have a format of your own, you can register it. Then chains with it can be checked, and written in brief:

```python
# driver.py
"""Registers a driver for RAR files, and uses it."""
from thirdparty.unipath import Form, parse_chain
from thirdparty.unipath.registry import Driver, register_driver

register_driver(Driver("ns", "rar", input_types=("dat",),
                       defaults=(("id.occurrence", "last"),)))

chain = parse_chain("file:/a.rar#rar:/b.txt")
print(chain.canonicalize())
print(chain.canonicalize().render(Form.BRIEF))
print(chain.validate())
```

```console
$ python3 driver.py
file:/a.rar#ns+rar:/b.txt?id.occurrence=last
file:/a.rar#rar:/b.txt
[]
```

`input_types` says what the step may follow, and that's what `validate` goes by. To have this done in every program that uses the package, another package can announce its drivers under the entry point `thirdparty.unipath.drivers`.

## Summary

Build steps with `dev`, `ns`, `dat` and `native`, and join them in a `Chain`. Read text with `parse_chain`. Call `validate` when you need to know whether a chain makes sense, and look at `partial` after resolving a path. Never glue.

You have all the pieces now. The next chapter is a collection of things to do with them.

## Try it

1. Add a step for the file `a#b.txt` in a tar to a chain, and print it. How is the name written?
2. What does `parse_chain("dev+usb:/") + parse_chain("ns+vfat:/a")` give? *(One chain with two steps.)*
3. Write a function that returns the folder that a file is in, as a unipath. Which step do you have to change, and which would you have to drop? *(The name of the last `ns` step up to its last `/`. The `dat` step has to go, and the `is.` keys of the file too.)*
