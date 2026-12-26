import os
import unittest

from tests.fixtures import FakeSystem, TempDirCase, gpt_disk, guid, mbr_sector
from thirdparty.unipath import Form, registry
from thirdparty.unipath.resolve import ResolveError, ResolveOptions
from thirdparty.unipath.resolve.common import Facts
from thirdparty.unipath.resolve.linux import LinuxProber

HELLO_SHA = "2cf24dba5fb0a30e26e83b2ac5b9e29e1b161e5c1fa7425e73043362938b9824"
NVME_SYS = "sys/devices/pci0000:00/0000:00:1d.0/0000:3d:00.0/nvme/nvme0/nvme0n1"
GUID_2 = "5e2a9a6c-1f08-4b7d-8c41-0d52aa77f19b"


class LinuxProberTest(TempDirCase):
    def setUp(self):
        self.fake = FakeSystem(self.make_dir())

    def probe(self, target, **options):
        options.setdefault("hash", ("sha256",))
        return LinuxProber(ResolveOptions(**options), self.fake.env()).probe(target)

    def canon(self, res):
        return res.chain.render(Form.CANONICAL)

    def facts(self, path, driver):
        f = Facts.from_stat(os.stat(path))
        return "is.inode=%d&is.mtime=%s" % (
            f.inode,
            registry.encode_time(registry.time_encoding_for(driver), f.mtime_ns),
        )

    def add_nvme(self):
        self.fake.node(
            259, 0, NVME_SYS, {"device/model": "Samsung SSD 980 ", "device/serial": "S64DNX0T123456"}
        )
        self.fake.node(259, 2, NVME_SYS + "/nvme0n1p2", {"partition": "2", "start": "2048"})

    def has_warn(self, res, text):
        return any(text in d.msg for d in res.diags)

    def test_nvme_gpt_ext4_with_udev(self):
        d = self.make_dir()
        target = self.write_file(d, "a.txt", "hello")
        self.add_nvme()
        self.fake.udev(259, 2, {"ID_PART_ENTRY_SCHEME": "gpt", "ID_PART_ENTRY_UUID": GUID_2.upper()})
        self.fake.mount(259, 2, "/", d, "ext4", "/dev/nvme0n1p2")
        res = self.probe(target)
        self.assertEqual(
            self.canon(res),
            "dev+nvme:/?hint.model=Samsung%20SSD%20980&hint.serial=S64DNX0T123456"
            "#dev+gpt:/?id.guid=" + GUID_2 + "&id.index=2"
            "#ns+ext4:/a.txt?"
            + self.facts(target, "ext4")
            + "#dat:/?is.hash=sha256:::"
            + HELLO_SHA
            + "&is.size=5",
        )
        self.assertFalse(res.partial)
        self.assertEqual(res.kind, "file")

    def test_gpt_read_directly_without_udev(self):
        d = self.make_dir()
        target = self.write_file(d, "a.txt", "hello")
        linux_fs = guid(0x0FC63DAF, 0x8483, 0x4772)
        g1 = guid(0x11111111, 1, 1, bytes([1]))
        g2 = guid(0x5E2A9A6C, 0x1F08, 0x4B7D, bytes([0x8C, 0x41, 0x0D, 0x52, 0xAA, 0x77, 0xF1, 0x9B]))
        self.add_nvme()
        self.fake.file(NVME_SYS + "/queue/logical_block_size", "512")
        self.fake.file(NVME_SYS + "/size", "8192")
        # Partition 2 starts at LBA 2048: matched by start, not just by number.
        self.fake.disks["nvme0n1"] = gpt_disk(
            512, 8192, guid(7, 7, 7), 128, [(linux_fs, g1, 100, 1000, "a"), (linux_fs, g2, 2048, 4000, "b")]
        )
        self.fake.mount(259, 2, "/", d, "ext4", "/dev/nvme0n1p2")
        self.assertIn("#dev+gpt:/?id.guid=" + GUID_2 + "&id.index=2#", self.canon(self.probe(target)))

    def test_unreadable_disk_keeps_index(self):
        d = self.make_dir()
        target = self.write_file(d, "a.txt", "hello")
        self.add_nvme()
        self.fake.udev(259, 2, {"ID_PART_ENTRY_SCHEME": "gpt"})  # GUID missing and the disk is unreadable
        self.fake.mount(259, 2, "/", d, "ext4", "/dev/nvme0n1p2")
        res = self.probe(target)
        self.assertIn("#dev+gpt:/?id.index=2#", self.canon(res))
        self.assertTrue(self.has_warn(res, "cannot read the partition table"))

    def test_mbr_on_sata(self):
        d = self.make_dir()
        target = self.write_file(d, "a.txt", "hello")
        sys = "sys/devices/pci0000:00/0000:00:17.0/ata1/host0/target0:0:0/0:0:0:0/block/sda"
        self.fake.node(8, 0, sys, {"device/model": "WDC WD10EZEX", "device/serial": "WD-1"})
        self.fake.node(8, 1, sys + "/sda1", {"partition": "1"})
        self.fake.udev(8, 1, {"ID_PART_ENTRY_SCHEME": "dos", "ID_PART_TABLE_UUID": "0a1b2c3d"})
        self.fake.mount(8, 1, "/", d, "xfs", "/dev/sda1")
        self.assertTrue(
            self.canon(self.probe(target)).startswith(
                "dev+sata:/?hint.model=WDC%20WD10EZEX&hint.serial=WD-1#dev+mbr:/?hint.signature=0a1b2c3d&id.index=1#ns+xfs:/a.txt?"
            )
        )

    def test_whole_disk_filesystem_on_usb(self):
        d = self.make_dir()
        target = self.write_file(d, "a.txt", "hello")
        sys = "sys/devices/pci0000:00/0000:00:14.0/usb1/1-1/1-1:1.0/host6/target6:0:0/6:0:0:0/block/sdb"
        self.fake.node(8, 16, sys, {"device/model": "Flash Disk"})
        self.fake.udev(8, 16, {"ID_SERIAL_SHORT": "AA0001"})
        self.fake.mount(8, 16, "/", d, "vfat", "/dev/sdb")
        self.assertTrue(
            self.canon(self.probe(target)).startswith(
                "dev+usb:/?hint.model=Flash%20Disk&hint.serial=AA0001#ns+vfat:/a.txt?"
            )
        )

    def test_luks_and_lvm_layers(self):
        d = self.make_dir()
        target = self.write_file(d, "a.txt", "hello")
        self.add_nvme()
        self.fake.udev(
            259,
            2,
            {"ID_PART_ENTRY_SCHEME": "gpt", "ID_PART_ENTRY_UUID": "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"},
        )
        self.fake.node(253, 0, "sys/devices/virtual/block/dm-0", {
            "dm/uuid": "CRYPT-LUKS2-0123456789abcdef0123456789abcdef-cryptroot", "dm/name": "cryptroot"})  # fmt: skip
        self.fake.file("sys/devices/virtual/block/dm-0/slaves/nvme0n1p2/dev", "259:2\n")
        self.fake.node(253, 1, "sys/devices/virtual/block/dm-1", {
            "dm/uuid": "LVM-" + "V" * 32 + "AbCdEfGhIjKlMnOpQrStUvWxYz012345", "dm/name": "my--vg-main"})  # fmt: skip
        self.fake.file("sys/devices/virtual/block/dm-1/slaves/dm-0/dev", "253:0\n")
        self.fake.mount(253, 1, "/", d, "ext4", "/dev/mapper/my--vg-main")
        res = self.probe(target)
        got = self.canon(res)
        for want in (
            "#dev+gpt:/?id.guid=aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee&id.index=2",
            "#dev+luks:/?id.uuid=01234567-89ab-cdef-0123-456789abcdef",
            "#dev+lvm:/?id.name=my-vg/main&id.uuid=AbCdEf-GhIj-KlMn-OpQr-StUv-WxYz-012345#ns+ext4:/a.txt?",
        ):
            self.assertIn(want, got)
        self.assertFalse(res.partial, res.diags)

    def test_lvm_spanning_two_devices_is_partial(self):
        d = self.make_dir()
        target = self.write_file(d, "a.txt", "hello")
        self.add_nvme()
        self.fake.udev(
            259,
            2,
            {"ID_PART_ENTRY_SCHEME": "gpt", "ID_PART_ENTRY_UUID": "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"},
        )
        self.fake.node(259, 3, NVME_SYS + "/nvme0n1p3", {"partition": "3"})
        self.fake.udev(
            259,
            3,
            {"ID_PART_ENTRY_SCHEME": "gpt", "ID_PART_ENTRY_UUID": "bbbbbbbb-bbbb-cccc-dddd-eeeeeeeeeeee"},
        )
        self.fake.node(
            253,
            0,
            "sys/devices/virtual/block/dm-0",
            {"dm/uuid": "LVM-" + "V" * 32 + "L" * 32, "dm/name": "vg-lv"},
        )
        self.fake.file("sys/devices/virtual/block/dm-0/slaves/nvme0n1p2/dev", "259:2\n")
        self.fake.file("sys/devices/virtual/block/dm-0/slaves/nvme0n1p3/dev", "259:3\n")
        self.fake.mount(253, 0, "/", d, "ext4", "/dev/mapper/vg-lv")
        res = self.probe(target)
        self.assertTrue(res.partial)
        self.assertTrue(self.has_warn(res, "spans 2 underlying devices"))
        self.assertIn("&id.index=2#dev+unknown:/#dev+lvm:/?", self.canon(res))
        self.assertIn("error", [p.severity for p in res.chain.validate()])

    def test_partition_of_unknown_kind_leaves_a_mark(self):
        d = self.make_dir()
        target = self.write_file(d, "a.txt", "hello")
        self.add_nvme()
        self.fake.mount(259, 2, "/", d, "ext4", "/dev/nvme0n1p2")  # no udev data, and the disk is unreadable
        res = self.probe(target)
        self.assertTrue(res.partial)
        self.assertIn("S64DNX0T123456#dev+unknown:/#ns+ext4:/a.txt?", self.canon(res))
        self.assertIn("error", [p.severity for p in res.chain.validate()])

    def test_mbr_read_directly_says_so(self):
        d = self.make_dir()
        target = self.write_file(d, "a.txt", "hello")
        self.add_nvme()
        self.fake.disks["nvme0n1"] = mbr_sector(0x0A1B2C3D, [(0x83, 1, 9), (0x83, 2048, 4000)])
        self.fake.mount(259, 2, "/", d, "ext4", "/dev/nvme0n1p2")
        res = self.probe(target)
        self.assertFalse(res.partial, res.diags)
        self.assertEqual(
            [(f.key, f.value, f.source) for f in res.elements[1].filters],
            [("id.index", "2", "sysfs"), ("hint.signature", "0a1b2c3d", "mbr")],
        )

    def test_file_replaced_before_hashing_drops_the_hash(self):
        from thirdparty.unipath.resolve import common
        from unittest import mock

        d = self.make_dir()
        target = self.write_file(d, "a.txt", "hello")
        old = self.facts(target, "tmpfs")
        self.fake.mount(0, 50, "/", d, "tmpfs", "tmpfs")
        real = common.hash_file

        def too_late(path, *rest):
            os.replace(self.write_file(d, "new.txt", "other"), path)
            return real(path, *rest)

        with mock.patch.object(common, "hash_file", too_late):
            res = self.probe(target)
        self.assertEqual(self.canon(res), "ns+tmpfs:/a.txt?" + old + "#dat:/?is.size=5")
        self.assertTrue(self.has_warn(res, "file changed before hashing"))

    def test_md_array(self):
        d = self.make_dir()
        target = self.write_file(d, "a.txt", "hello")
        self.add_nvme()
        self.fake.udev(
            259,
            2,
            {"ID_PART_ENTRY_SCHEME": "gpt", "ID_PART_ENTRY_UUID": "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"},
        )
        self.fake.node(9, 0, "sys/devices/virtual/block/md0")
        self.fake.udev(9, 0, {"MD_UUID": "11111111:22222222:33333333:44444444"})
        self.fake.file("sys/devices/virtual/block/md0/slaves/nvme0n1p2/dev", "259:2\n")
        self.fake.mount(9, 0, "/", d, "ext4", "/dev/md0")
        res = self.probe(target)
        self.assertIn(
            "#dev+md:/?id.uuid=11111111:22222222:33333333:44444444#ns+ext4:/a.txt?", self.canon(res)
        )
        self.assertFalse(res.partial)

    def test_loop_device_over_file_on_partition(self):
        dir_a, dir_b = self.make_dir(), self.make_dir()
        image = self.write_file(dir_a, "disk.img", "raw image bytes")
        target = self.write_file(dir_b, "inner.txt", "hello")
        self.add_nvme()
        self.fake.udev(259, 2, {"ID_PART_ENTRY_SCHEME": "gpt", "ID_PART_ENTRY_UUID": GUID_2})
        self.fake.mount(259, 2, "/", dir_a, "ext4", "/dev/nvme0n1p2")
        loop = "sys/devices/virtual/block/loop0"
        self.fake.node(7, 0, loop, {"loop/backing_file": image})
        self.fake.node(7, 1, loop + "/loop0p1", {"partition": "1"})
        self.fake.udev(7, 1, {"ID_PART_ENTRY_SCHEME": "dos", "ID_PART_TABLE_UUID": "deadbeef"})
        self.fake.mount(7, 1, "/", dir_b, "ext4", "/dev/loop0p1")
        res = self.probe(target)
        got = self.canon(res)
        want = (
            "#ns+ext4:/disk.img?"
            + self.facts(image, "ext4")
            + "#dev+mbr:/?hint.signature=deadbeef&id.index=1"
            "#ns+ext4:/inner.txt?"
            + self.facts(target, "ext4")
            + "#dat:/?is.hash=sha256:::"
            + HELLO_SHA
            + "&is.size=5"
        )
        self.assertTrue(got.startswith("dev+nvme:/?"))
        self.assertIn(want, got)
        self.assertEqual(got.count("#dat:"), 1)  # the backing file's dat tail is dropped
        self.assertFalse(res.partial, res.diags)

    def test_loop_cycle_is_cut(self):
        d = self.make_dir()
        image = self.write_file(d, "x.img", "data")
        target = self.write_file(d, "y", "hello")
        self.fake.node(7, 0, "sys/devices/virtual/block/loop0", {"loop/backing_file": image})
        self.fake.mount(7, 0, "/", d, "ext4", "/dev/loop0")  # the image lives on the file system it backs
        res = self.probe(target, max_depth=3)
        self.assertTrue(res.partial)
        self.assertTrue(self.has_warn(res, "loop device nesting deeper than 3"))

    def test_deleted_loop_backing_file(self):
        d = self.make_dir()
        target = self.write_file(d, "y", "hello")
        self.fake.node(7, 0, "sys/devices/virtual/block/loop0", {"loop/backing_file": "/x/y.img (deleted)"})
        self.fake.mount(7, 0, "/", d, "ext4", "/dev/loop0")
        res = self.probe(target)
        self.assertTrue(res.partial)
        self.assertTrue(self.has_warn(res, "was deleted"))

    def test_btrfs_subvolume(self):
        d = self.make_dir()
        target = self.write_file(d, "a.txt", "hello")
        self.add_nvme()
        self.fake.udev(259, 2, {"ID_PART_ENTRY_SCHEME": "gpt", "ID_PART_ENTRY_UUID": GUID_2})
        self.fake.devnum["/dev/nvme0n1p2"] = (259, 2)
        self.fake.mount(0, 45, "/@home", d, "btrfs", "/dev/nvme0n1p2")
        res = self.probe(target)
        self.assertIn("#ns+btrfs:/@home/a.txt?", self.canon(res))
        self.assertFalse(res.partial, res.diags)

    def test_tmpfs_is_partial(self):
        d = self.make_dir()
        target = self.write_file(d, "a.txt", "hello")
        self.fake.mount(0, 50, "/", d, "tmpfs", "tmpfs")
        res = self.probe(target)
        self.assertEqual(
            self.canon(res),
            "ns+tmpfs:/a.txt?"
            + self.facts(target, "tmpfs")
            + "#dat:/?is.hash=sha256:::"
            + HELLO_SHA
            + "&is.size=5",
        )
        self.assertTrue(res.partial)

    def test_network_mounts(self):
        d = self.make_dir()
        target = self.write_file(d, "sub.txt", "hello")
        self.fake.mount(0, 60, "/", d, "cifs", "//FileServer/share", "rw,username=bob,password=SECRET")
        res = self.probe(target)
        got = self.canon(res)
        self.assertTrue(got.startswith("smb://fileserver/share/sub.txt?cred.user=bob&is."), got)
        self.assertNotIn("SECRET", got)
        self.assertFalse(res.partial)

        self.fake.mounts.clear()
        self.fake.mount(0, 61, "/", d, "nfs4", "NAS.example.com:/export/data")
        res = self.probe(target)
        self.assertTrue(self.canon(res).startswith("nfs://nas.example.com/export/data/sub.txt?is."))
        self.assertFalse(res.partial)

    def test_directory_no_hash_and_max_bytes(self):
        d = self.make_dir()
        target = self.write_file(d, "a.txt", "hello")
        self.fake.mount(0, 50, "/", d, "tmpfs", "tmpfs")
        res = self.probe(d)
        self.assertNotIn("#dat:", self.canon(res))
        self.assertEqual(res.kind, "dir")
        self.assertTrue(self.canon(self.probe(target, no_hash=True)).endswith("#dat:/?is.size=5"))
        self.assertTrue(self.canon(self.probe(target, max_bytes=3)).endswith("#dat:/?is.size=5"))

    def test_symlink_follow_and_no_follow(self):
        d = self.make_dir()
        self.write_file(d, "real.txt", "hello")
        link = os.path.join(d, "link")
        os.symlink("real.txt", link)
        self.fake.mount(0, 50, "/", d, "tmpfs", "tmpfs")
        self.assertIn("ns+tmpfs:/real.txt?", self.canon(self.probe(link)))
        got = self.canon(self.probe(link, no_follow=True))
        self.assertIn("ns+tmpfs:/link?", got)
        self.assertNotIn("#dat:", got)

    def test_file_changed_while_hashing_drops_the_hash(self):
        from thirdparty.unipath import hashing
        from unittest import mock

        d = self.make_dir()
        target = self.write_file(d, "a.txt", "hello")
        self.fake.mount(0, 50, "/", d, "tmpfs", "tmpfs")
        real = hashing.compute

        def shrinking(stream, algorithms):
            result = real(stream, algorithms)
            result.size -= 1  # as if the file had shrunk during the read
            return result

        with mock.patch.object(hashing, "compute", shrinking):
            res = self.probe(target)
        self.assertTrue(self.canon(res).endswith("#dat:/?is.size=5"))
        self.assertTrue(self.has_warn(res, "file changed while hashing"))

    def test_missing_target_and_unmounted_path_are_errors(self):
        self.fake.mount(0, 50, "/", "/nowhere", "tmpfs", "tmpfs")
        with self.assertRaises(OSError):
            self.probe(os.path.join(self.make_dir(), "nope"))
        d = self.make_dir()
        target = self.write_file(d, "a.txt", "x")
        with self.assertRaises(ResolveError):
            self.probe(target)  # no mount covers it

    def test_unknown_fs_type_is_kept_and_warned(self):
        d = self.make_dir()
        target = self.write_file(d, "a.txt", "hello")
        self.add_nvme()
        self.fake.udev(259, 2, {"ID_PART_ENTRY_SCHEME": "gpt", "ID_PART_ENTRY_UUID": GUID_2})
        self.fake.mount(259, 2, "/", d, "weird_fs", "/dev/nvme0n1p2")
        res = self.probe(target)
        self.assertIn("#ns+weird-fs:/a.txt?", self.canon(res))
        self.assertTrue(self.has_warn(res, "not in the registry"))
        self.assertFalse(res.partial)


if __name__ == "__main__":
    unittest.main()
