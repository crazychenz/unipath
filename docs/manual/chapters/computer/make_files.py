#!/usr/bin/env python3
"""Make a small computer out of files, for the examples of the manual. Usage: make_files.py DIRECTORY

DIRECTORY gets a folder for each file system the computer has mounted (home, stick, image, team, scratch), and `pc`: copies of the files in
/proc, /sys and /run in which Linux describes disks and mounts. `unipath resolve --sysroot pc` reads those and not the
ones of your own computer. Standard library only.
"""
import gzip
import io
import json
import os
import struct
import sys
import tarfile
import zipfile
from pathlib import Path

if len(sys.argv) != 2:
    sys.exit(__doc__)
HERE = Path(sys.argv[1]).resolve()
PC = HERE / "pc"
WHEN = 1764323998  # 28 November 2025, 09:59:58 UTC


def put(path, content, when=WHEN):
    path = HERE / path
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content if isinstance(content, bytes) else content.encode())
    os.utime(path, (when, when))


# --- what is on the disks ---------------------------------------------------------

def safetensors(tensors):
    head, data = {}, b""
    for name, values in tensors.items():
        raw = struct.pack("<%df" % len(values), *values)
        head[name] = {"dtype": "F32", "shape": [len(values)], "data_offsets": [len(data), len(data) + len(raw)]}
        data += raw
    text = json.dumps(head, separators=(",", ":")).encode()
    text += b" " * (-len(text) % 8)
    return struct.pack("<Q", len(text)) + text + data


def zipped(name, content):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(zipfile.ZipInfo(name), content, zipfile.ZIP_DEFLATED)
    return out.getvalue()


def tarred(*files):
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w", format=tarfile.USTAR_FORMAT) as tar:
        for name, content in files:
            entry = tarfile.TarInfo(name)
            entry.size = len(content)
            tar.addfile(entry, io.BytesIO(content))
    return out.getvalue()


model = safetensors({"weight": [1.0, 2.0, 3.0], "bias": [0.5, -0.25]})
put("home/models/bias.safetensors", model)
put("home/models/delivery.tar.gz", gzip.compress(tarred(("release.zip", zipped("model.safetensors", model))), mtime=0))
put("home/models/big-00001-of-00002.safetensors", safetensors({"layer.0": [1.0, 1.5]}))
put("home/models/big-00002-of-00002.safetensors", safetensors({"layer.1": [2.0, 2.5, 3.0]}))
put("home/models/big.safetensors.index.json", json.dumps({
    "metadata": {"total_size": 20},
    "weight_map": {"layer.0": "big-00001-of-00002.safetensors", "layer.1": "big-00002-of-00002.safetensors"}}))
put("home/letter.txt", "hello\n")
put("home/why? 100% #1.txt", "a name with everything in it\n")
put("home/backup.img", "the file behind the mounted image\n")
put("stick/letter.txt", "hello\n", WHEN - 86400)
put("stick/old.tar", tarred(("notes.txt", b"first try\n"), ("plan #2.txt", b"buy milk\n"), ("notes.txt", b"second try\n")))
put("image/letter.txt", "hello\n")
put("team/plan.txt", "a file on a server\n")
put("scratch/notes.txt", "gone after the next start\n")

# --- how Linux describes the disks ------------------------------------------------

MOUNTS = []


def device(number, folder, udev=None, slaves=(), **files):
    """A block device: its folder in /sys, the link from its number, and what udev knows of it."""
    put(f"pc/{folder}/dev", number + "\n")
    for name, value in files.items():
        put(f"pc/{folder}/{name.replace('__', '/')}", value + "\n")
    for name, below in slaves:
        put(f"pc/{folder}/slaves/{name}/dev", below + "\n")
    link = PC / "sys/dev/block" / number
    link.parent.mkdir(parents=True, exist_ok=True)
    link.unlink(missing_ok=True)
    link.symlink_to("../../" + folder.removeprefix("sys/"))
    if udev:
        put(f"pc/run/udev/data/b{number}", "".join(f"E:{k}={v}\n" for k, v in udev.items()))


def mount(number, folder, fstype, source, options="rw"):
    point = str(HERE / folder).replace(" ", "\\040")
    MOUNTS.append(f"{len(MOUNTS) + 20} 1 {number} / {point} rw - {fstype} {source} {options}")


ssd = "sys/devices/pci0000:00/0000:00:1d.0/nvme/nvme0/nvme0n1"
device("259:0", ssd, device__model="Samsung SSD 980", device__serial="S64DNX0T123456")
device("259:2", ssd + "/nvme0n1p2", partition="2", start="2048", udev={
    "ID_PART_ENTRY_SCHEME": "gpt", "ID_PART_ENTRY_UUID": "5e2a9a6c-1f08-4b7d-8c41-0d52aa77f19b"})
device("253:0", "sys/devices/virtual/block/dm-0", slaves=[("nvme0n1p2", "259:2")],
       dm__name="unlocked", dm__uuid="CRYPT-LUKS2-0123456789abcdef0123456789abcdef-unlocked")
device("253:1", "sys/devices/virtual/block/dm-1", slaves=[("dm-0", "253:0")],
       dm__name="laptop-home", dm__uuid="LVM-" + "V" * 32 + "AbCdEfGhIjKlMnOpQrStUvWxYz012345")
usb = "sys/devices/pci0000:00/0000:00:14.0/usb1/1-1/host6/block/sdb"
device("8:16", usb, device__model="Flash Disk", udev={"ID_SERIAL_SHORT": "AA0001"})
device("8:17", usb + "/sdb1", partition="1", udev={"ID_PART_ENTRY_SCHEME": "dos", "ID_PART_TABLE_UUID": "0a1b2c3d"})
device("7:0", "sys/devices/virtual/block/loop0", loop__backing_file=str(HERE / "home/backup.img"))

MOUNTS.append("19 1 259:2 / / rw - ext4 /dev/nvme0n1p2 rw")
mount("253:1", "home", "ext4", "/dev/mapper/laptop-home")
mount("8:17", "stick", "vfat", "/dev/sdb1")
mount("7:0", "image", "iso9660", "/dev/loop0")
mount("0:50", "team", "cifs", "//Server/Projects", "rw,username=ana")
mount("0:45", "scratch", "tmpfs", "tmpfs")
put("pc/proc/self/mountinfo", "\n".join(MOUNTS) + "\n")
