"""Prints a unipath for each tensor of a Safetensors file. Usage: tensors.py FILE"""
import json
import struct
import sys
from pathlib import Path

from thirdparty.unipath import Chain, native, ns

path = Path(sys.argv[1]).resolve()
with path.open("rb") as f:
    length, = struct.unpack("<Q", f.read(8))
    header = json.loads(f.read(length))
file = Chain.of(native("file", path="/" + path.name))  # a short path, for the page
for name in header:
    if name != "__metadata__":
        print(file + ns("safetensors", "/" + name))
