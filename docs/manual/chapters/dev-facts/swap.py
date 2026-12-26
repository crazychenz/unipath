"""Puts another file in the place of the letter, between the moment its date is read and the moment it's opened."""
import os

from thirdparty.unipath import ResolveOptions, resolve_path
from thirdparty.unipath.resolve import common

calculate = common.hash_file


def too_late(path, algorithms, facts, result):
    with open("other.txt", "w") as f:
        f.write("another letter\n")
    os.replace("other.txt", path)
    return calculate(path, algorithms, facts, result)


common.hash_file = too_late
result = resolve_path("home/letter.txt", ResolveOptions(sysroot="pc"))
now = os.stat("home/letter.txt")
print("inode in the chain is the file's:", result.chain[-2].filter("is.inode") == str(now.st_ino))
print("checksum in the chain:", result.chain[-1].filter("is.hash"))
print("warnings:", [d.msg for d in result.diags])
