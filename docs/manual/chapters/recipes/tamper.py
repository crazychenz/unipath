"""Changes the last byte of a file, and sets the date back so that it doesn't show. Usage: tamper.py FILE"""
import os
import sys

before = os.stat(sys.argv[1])
with open(sys.argv[1], "r+b") as f:
    f.seek(-1, os.SEEK_END)
    f.write(b"\x01")
os.utime(sys.argv[1], ns=(before.st_atime_ns, before.st_mtime_ns))
