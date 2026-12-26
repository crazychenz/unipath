"""Finds files with the same contents, wherever they are. Usage: copies.py FILE..."""
import sys
from collections import defaultdict

from thirdparty.unipath import Form, ResolveOptions, resolve_path

found = defaultdict(list)
for path in sys.argv[1:]:
    # The last step has the checksum, and the others are the place.
    chain = resolve_path(path, ResolveOptions(sysroot="pc")).chain
    found[chain[-1].filter("is.hash")].append(chain[:-1])
for checksum, places in found.items():
    if len(places) > 1:
        print(checksum[:24] + "...", "is in", len(places), "places:")
        for chain in places:
            first, last = chain[0], chain[-1]
            print("   %d steps, from %s to %s:/%s" % (
                len(chain), first.scheme(Form.BRIEF), last.driver, last.name))
