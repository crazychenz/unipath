"""Prints the whole address of something in a file. Usage: address.py FILE STEPS"""
import sys

from thirdparty.unipath import ResolveOptions, parse_chain, resolve_path

file, inside = sys.argv[1:]
found = resolve_path(file, ResolveOptions(sysroot="pc"))
if found.partial:
    sys.exit("no complete address: " + "; ".join(d.msg for d in found.diags))
print(found.chain + parse_chain(inside))
