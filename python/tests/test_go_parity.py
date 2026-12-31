"""Differential test: Go, Python and Rust resolve the same fixture paths.

Set UNIPATH_GO_BIN and/or UNIPATH_RUST_BIN to compiled tools. They run with --sysroot over the same generated fake /proc, /sys and
/run tree and the same temporary target files, and their stdout and exit status are
compared. Wording of diagnostics on stderr is not compared.
"""

import json
import os
import subprocess
import sys
import unittest

from tests.fixtures import FakeSystem, TempDirCase, gpt_disk, guid

BINARIES = [os.environ.get(name, "") for name in ("UNIPATH_GO_BIN", "UNIPATH_RUST_BIN")]
BINARIES = [path for path in BINARIES if os.path.isfile(path)]
NVME_SYS = "sys/devices/pci0000:00/0000:00:1d.0/0000:3d:00.0/nvme/nvme0/nvme0n1"
SRC = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src")


@unittest.skipUnless(BINARIES, "set UNIPATH_GO_BIN or UNIPATH_RUST_BIN")
class ResolverParityTest(TempDirCase):
    def setUp(self):
        self.fake = FakeSystem(self.make_dir())
        self.files = self.make_dir()
        self.target = self.write_file(self.files, "a.txt", "hello")
        self.write_file(self.files, "empty", "")

    def run_resolvers(self, *args, paths=None):
        paths = paths or [self.target]
        self.fake.env()  # writes mountinfo
        for name, image in self.fake.disks.items():
            os.makedirs(os.path.join(self.fake.root, "dev"), exist_ok=True)
            with open(os.path.join(self.fake.root, "dev", name), "wb") as handle:
                handle.write(image)
        common = ["resolve", "--sysroot", self.fake.root, *args, *paths]
        env = dict(os.environ, PYTHONPATH=SRC)
        py = subprocess.run(
            [sys.executable, "-m", "thirdparty.unipath", *common], capture_output=True, text=True, env=env
        )
        for binary in BINARIES:
            with self.subTest(binary=binary, args=args):
                result = subprocess.run([binary, *common], capture_output=True, text=True)
                self.assertEqual(py.returncode, result.returncode, (py.stderr, result.stderr))
                if "--json" in args:
                    self.assertEqual(self.without_wording(py.stdout), self.without_wording(result.stdout))
                else:
                    self.assertEqual(py.stdout, result.stdout)
        return py.stdout

    @staticmethod
    def without_wording(text):
        data = json.loads(text)
        for result in data:
            result.pop("error", None)
            for diag in result.get("diagnostics", []):
                diag["msg"] = ""
        return data

    def all_modes(self):
        for args in (
            (),
            ("--brief",),
            ("--lines",),
            ("--json",),
            ("--no-hash",),
            ("--hash", "md5,crc32,sha512"),
            ("-P",),
        ):
            self.run_resolvers(*args)

    def add_nvme(self):
        self.fake.node(
            259, 0, NVME_SYS, {"device/model": "Samsung SSD 980 ", "device/serial": "S64DNX0T123456"}
        )
        self.fake.node(259, 2, NVME_SYS + "/nvme0n1p2", {"partition": "2", "start": "2048"})

    def test_partition_with_udev(self):
        self.add_nvme()
        self.fake.udev(
            259,
            2,
            {"ID_PART_ENTRY_SCHEME": "gpt", "ID_PART_ENTRY_UUID": "5E2A9A6C-1F08-4B7D-8C41-0D52AA77F19B"},
        )
        self.fake.mount(259, 2, "/", self.files, "ext4", "/dev/nvme0n1p2")
        self.all_modes()

    def test_gpt_read_from_disk_and_unreadable_disk(self):
        self.add_nvme()
        self.fake.file(NVME_SYS + "/queue/logical_block_size", "512")
        self.fake.file(NVME_SYS + "/size", "8192")
        self.fake.mount(259, 2, "/", self.files, "ext4", "/dev/nvme0n1p2")
        self.fake.udev(259, 2, {"ID_PART_ENTRY_SCHEME": "gpt"})
        self.run_resolvers()  # unreadable: keeps id.index only
        self.fake.disks["nvme0n1"] = gpt_disk(512, 8192, guid(7, 7, 7), 128, [
            (guid(1, 1, 1), guid(0x11111111, 1, 1, bytes([1])), 100, 1000, "a"),
            (guid(1, 1, 1), guid(0x5E2A9A6C, 0x1F08, 0x4B7D, bytes([0x8C, 0x41, 0x0D, 0x52, 0xAA, 0x77, 0xF1, 0x9B])), 2048, 4000, "b"),
        ])  # fmt: skip
        self.run_resolvers()

    def test_gpt_backup_and_raw_mbr(self):
        self.add_nvme()
        self.fake.file(NVME_SYS + "/size", "4096")
        self.fake.mount(259, 2, "/", self.files, "ext4", "/dev/nvme0n1p2")
        self.fake.disks["nvme0n1"] = gpt_disk(
            512, 4096, guid(7, 7, 7), 128,
            [(guid(1, 1, 1), guid(2, 2, 2), 2048, 3000, "volume")],
            corrupt_primary_entries=True,
        )
        self.run_resolvers("--json")
        from tests.fixtures import mbr_sector
        self.fake.disks["nvme0n1"] = mbr_sector(0x0A1B2C3D, [(0x83, 2048, 1000)])
        self.run_resolvers("--json")

    def test_bind_mount_raw_names_and_last_tie(self):
        self.fake.mount(0, 50, "/", self.files, "tmpfs", "tmpfs")
        self.fake.mount(0, 52, "/export\\040subdir", self.files, "nfs4", "host:/data")
        path = os.fsencode(self.files) + b"/file-\xff"
        with open(path, "wb") as handle:
            handle.write(b"fixture")
        self.run_resolvers("--json", "--no-hash", paths=[os.fsdecode(path)])

    def test_mbr_on_sata_and_usb(self):
        sys = "sys/devices/pci0000:00/0000:00:17.0/ata1/host0/target0:0:0/0:0:0:0/block/sda"
        self.fake.node(8, 0, sys, {"device/model": "WDC WD10EZEX", "device/serial": "WD-1"})
        self.fake.node(8, 1, sys + "/sda1", {"partition": "1"})
        self.fake.udev(8, 1, {"ID_PART_ENTRY_SCHEME": "dos", "ID_PART_TABLE_UUID": "0a1b2c3d"})
        self.fake.mount(8, 1, "/", self.files, "xfs", "/dev/sda1")
        self.all_modes()

    def test_luks_lvm_stack(self):
        self.add_nvme()
        self.fake.udev(
            259,
            2,
            {"ID_PART_ENTRY_SCHEME": "gpt", "ID_PART_ENTRY_UUID": "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"},
        )
        self.fake.node(
            253,
            0,
            "sys/devices/virtual/block/dm-0",
            {"dm/uuid": "CRYPT-LUKS2-0123456789abcdef0123456789abcdef-c", "dm/name": "c"},
        )
        self.fake.file("sys/devices/virtual/block/dm-0/slaves/nvme0n1p2/dev", "259:2\n")
        self.fake.node(
            253,
            1,
            "sys/devices/virtual/block/dm-1",
            {"dm/uuid": "LVM-" + "V" * 32 + "AbCdEfGhIjKlMnOpQrStUvWxYz012345", "dm/name": "my--vg-main"},
        )
        self.fake.file("sys/devices/virtual/block/dm-1/slaves/dm-0/dev", "253:0\n")
        self.fake.mount(253, 1, "/", self.files, "ext4", "/dev/mapper/my--vg-main")
        self.all_modes()

    def test_loop_over_file(self):
        other = self.make_dir()
        image = self.write_file(other, "disk.img", "raw")
        self.add_nvme()
        self.fake.udev(
            259,
            2,
            {"ID_PART_ENTRY_SCHEME": "gpt", "ID_PART_ENTRY_UUID": "5e2a9a6c-1f08-4b7d-8c41-0d52aa77f19b"},
        )
        self.fake.mount(259, 2, "/", other, "ext4", "/dev/nvme0n1p2")
        self.fake.node(7, 0, "sys/devices/virtual/block/loop0", {"loop/backing_file": image})
        self.fake.node(7, 1, "sys/devices/virtual/block/loop0/loop0p1", {"partition": "1"})
        self.fake.udev(7, 1, {"ID_PART_ENTRY_SCHEME": "dos", "ID_PART_TABLE_UUID": "deadbeef"})
        self.fake.mount(7, 1, "/", self.files, "ext4", "/dev/loop0p1")
        self.all_modes()

    def test_tmpfs_network_and_special_names(self):
        self.fake.mount(0, 50, "/", self.files, "tmpfs", "tmpfs")
        weird = self.write_file(self.files, "we ird#name'?.txt", "x")
        self.run_resolvers(paths=[self.target, self.files, weird, os.path.join(self.files, "nope")])
        self.run_resolvers("--json", paths=[self.target, os.path.join(self.files, "nope")])
        self.run_resolvers("--strict")
        self.fake.mounts.clear()
        self.fake.mount(
            0, 60, "/", self.files, "cifs", "//fileserver/share", "rw,username=bob,password=SECRET"
        )
        self.run_resolvers()
        self.fake.mounts.clear()
        self.fake.mount(0, 61, "/", self.files, "nfs4", "nas.example.com:/export/data")
        self.run_resolvers()

    def test_directory_empty_file_and_symlink(self):
        link = os.path.join(self.files, "link")
        os.symlink("a.txt", link)
        self.fake.mount(0, 50, "/", self.files, "tmpfs", "tmpfs")
        self.run_resolvers("--json", paths=[self.files, os.path.join(self.files, "empty"), link])
        self.run_resolvers("--no-follow", "--lines", paths=[link])
        self.run_resolvers("--max-bytes", "3")


if __name__ == "__main__":
    unittest.main()
