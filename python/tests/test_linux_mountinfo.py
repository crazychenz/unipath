import unittest

from thirdparty.unipath.resolve import mountinfo
from thirdparty.unipath.resolve.mountinfo import Mount

SAMPLE = r"""22 1 259:2 / / rw,relatime shared:1 - ext4 /dev/nvme0n1p2 rw,errors=remount-ro
23 22 0:21 / /proc rw,nosuid shared:12 - proc proc rw
30 22 253:1 /@home /home rw - btrfs /dev/mapper/vg-home rw,subvol=/@home
31 22 8:17 / /mnt/my\040disk rw - vfat /dev/sdb1 rw
32 22 8:33 / /mnt/my\040disk/inner rw - ext4 /dev/sdc1 rw
33 22 8:49 / /mnt/my\040disk/inner rw - xfs /dev/sdd1 rw
garbage line
34 22 x:y / /bad rw - ext4 /dev/x rw
"""


class MountinfoTest(unittest.TestCase):
    def setUp(self):
        self.mounts = mountinfo.parse(SAMPLE.splitlines())

    def test_parse_skips_malformed_lines(self):
        self.assertEqual(len(self.mounts), 6)
        root = self.mounts[0]
        self.assertEqual(
            (root.major, root.minor, root.fstype, root.source), (259, 2, "ext4", "/dev/nvme0n1p2")
        )
        self.assertEqual(root.super_opts, "rw,errors=remount-ro")

    def test_octal_escapes(self):
        self.assertEqual(self.mounts[3].point, "/mnt/my disk")
        self.assertEqual(mountinfo.unescape(r"a\134b\011"), "a\\b\t")
        self.assertEqual(mountinfo.unescape(r"\12"), r"\12")  # needs three digits

    def test_longest_prefix_by_component(self):
        self.assertEqual(mountinfo.find_mount(self.mounts, "/proc/self/status").point, "/proc")
        self.assertEqual(mountinfo.find_mount(self.mounts, "/procfoo/x").point, "/")
        self.assertEqual(mountinfo.find_mount(self.mounts, "/mnt/my disk/a").source, "/dev/sdb1")

    def test_last_of_stacked_mounts_wins(self):
        self.assertEqual(mountinfo.find_mount(self.mounts, "/mnt/my disk/inner/f").source, "/dev/sdd1")

    def test_ns_path(self):
        home = self.mounts[2]
        self.assertEqual(mountinfo.ns_path(home, "/home/me/a.txt"), "@home/me/a.txt")
        self.assertEqual(mountinfo.ns_path(home, "/home"), "@home")
        self.assertEqual(mountinfo.ns_path(self.mounts[0], "/etc/passwd"), "etc/passwd")
        self.assertEqual(mountinfo.ns_path(self.mounts[0], "/"), "")
        self.assertEqual(mountinfo.ns_path(Mount(1, 1, 0, 0, "/", "/mnt/x", "", "ext4", "s"), "/mnt/x"), "")

    def test_clean(self):
        self.assertEqual(mountinfo.clean("//a//b/../c"), "/a/c")


if __name__ == "__main__":
    unittest.main()
