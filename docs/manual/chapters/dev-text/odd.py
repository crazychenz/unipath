"""Gives files names that make trouble, and shows how they look in a unipath and after reading it back."""
import os

from thirdparty.unipath import ResolveOptions, parse_chain, resolve_path

for name in (b"caf\xe9.txt", "caf\u00e9.txt".encode(), b"100%41.txt", b"it's.txt", b"two\nlines"):
    path = os.fsdecode(b"home/" + name)
    open(path, "w").close()
    step = resolve_path(path, ResolveOptions(sysroot="pc", no_hash=True)).chain[-2]
    text = str(step).partition("?")[0]
    back = os.fsencode(parse_chain(text)[0].name)
    print("%-18r %-28s %s" % (name, text, back == name))
