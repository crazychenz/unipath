"""Reads the partition table of three disks: a good one, one with a damaged start, and one that is damaged twice."""
import subprocess

from thirdparty.unipath.partition import gpt

SIZE, SECTOR = 4 << 20, 512
layout = ("label: gpt\nlabel-id: 7D3C2B1A-0000-4000-8000-000000000001\n"
          "start=2048, size=2048, uuid=5E2A9A6C-1F08-4B7D-8C41-0D52AA77F19B, name=data\n")
with open("disk.img", "wb") as f:
    f.truncate(SIZE)
subprocess.run(["/usr/sbin/sfdisk", "-q", "disk.img"], input=layout, text=True, check=True)

with open("disk.img", "r+b") as disk:
    for damage in (None, SECTOR + 60, SIZE - SECTOR + 60):  # nothing, then the first header, then the copy at the end
        if damage:
            disk.seek(damage)
            disk.write(b"\xff\xff")
        try:
            table = gpt.parse(disk, SECTOR, SIZE)
            print(table.entries[0].guid, "from the copy" if table.used_backup else "from the start of the disk")
        except gpt.BadGPT as error:
            print("no table:", error)
