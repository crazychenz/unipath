"""Prints a unipath for each file in a tar. Usage: inventory.py FILE.tar"""
import sys
import tarfile
from collections import Counter
from pathlib import Path

from thirdparty.unipath import Chain, native, ns

path = Path(sys.argv[1])
archive = Chain.of(native("file", path="/%s" % path))
seen = Counter()
for entry in tarfile.open(path):
    seen[entry.name] += 1
    print(archive + ns("tar", "/" + entry.name,
                       id_occurrence=seen[entry.name], is_size=entry.size))
