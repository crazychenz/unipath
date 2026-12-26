import unittest

from thirdparty.unipath import Form
from thirdparty.unipath.resolve import windows
from thirdparty.unipath.resolve.common import ResolveResult
from thirdparty.unipath.resolve.windows import DiskInfo, VolumeInfo


def build(volume):
    res = ResolveResult()
    windows.build(res, volume)
    return res, res.chain.render(Form.CANONICAL)


class WindowsLogicTest(unittest.TestCase):
    def test_parse_unc(self):
        self.assertEqual(windows.parse_unc("\\\\?\\UNC\\host\\share\\a\\b"), ("host", "share", "a\\b"))
        self.assertEqual(windows.parse_unc("\\\\host\\share"), ("host", "share", ""))
        self.assertIsNone(windows.parse_unc("\\\\?\\C:\\Users"))
        self.assertIsNone(windows.parse_unc("C:\\x"))
        self.assertIsNone(windows.parse_unc("\\\\host"))

    def test_ns_path(self):
        self.assertEqual(
            windows.ns_path("\\\\?\\C:\\Users\\a\\doc.txt:Zone.Identifier", "C:\\"),
            "Users/a/doc.txt:Zone.Identifier",
        )
        self.assertEqual(
            windows.ns_path("\\\\?\\c:\\Users\\a", "C:\\"), "Users/a"
        )  # case-insensitive mount prefix
        self.assertEqual(windows.ns_path("\\\\?\\D:\\x", "C:\\"), "x")  # drive letter fallback
        self.assertEqual(windows.ns_path("C:\\", "C:\\"), "")

    def test_bus_driver(self):
        self.assertEqual(windows.bus_driver(0x11), ("nvme", True))
        self.assertEqual(windows.bus_driver(0x0B), ("sata", True))
        self.assertEqual(windows.bus_driver(0x07), ("usb", True))
        self.assertEqual(windows.bus_driver(0xFF), ("disk", False))

    def test_gpt_disk(self):
        guid = bytes(
            [0x6C, 0x9A, 0x2A, 0x5E, 0x08, 0x1F, 0x7D, 0x4B, 0x8C, 0x41, 0x0D, 0x52, 0xAA, 0x77, 0xF1, 0x9B]
        )
        disk = DiskInfo(bus_type=0x11, product="Samsung SSD 980 ", serial=" S1", partition_style=1, has_partition=True,
                        partition_number=2, gpt_id=guid, extents=1)  # fmt: skip
        res, text = build(VolumeInfo("\\\\?\\C:\\Users\\a.txt", "C:\\", "NTFS", drive_type=3, disk=disk))
        self.assertEqual(
            text,
            "dev+nvme:/?hint.model=Samsung%20SSD%20980&hint.serial=S1"
            "#dev+gpt:/?id.guid=5e2a9a6c-1f08-4b7d-8c41-0d52aa77f19b&id.index=2#ns+ntfs:/Users/a.txt",
        )
        self.assertFalse(res.partial)

    def test_mbr_disk_and_whole_disk(self):
        disk = DiskInfo(
            bus_type=0x07,
            partition_style=0,
            has_partition=True,
            partition_number=1,
            mbr_signature=0xDEADBEEF,
            extents=1,
        )
        self.assertEqual(
            build(VolumeInfo("\\\\?\\E:\\f", "E:\\", "FAT32", drive_type=2, disk=disk))[1],
            "dev+usb:/#dev+mbr:/?hint.signature=deadbeef&id.index=1#ns+vfat:/f",
        )
        self.assertEqual(
            build(VolumeInfo("\\\\?\\E:\\f", "E:\\", "exFAT", disk=DiskInfo(bus_type=0x07)))[1],
            "dev+usb:/#ns+exfat:/f",
        )

    def test_unc_and_optical(self):
        self.assertEqual(
            build(VolumeInfo("\\\\?\\UNC\\Host\\share\\a\\b.txt"))[1], "smb://host/share/a/b.txt"
        )
        res, text = build(VolumeInfo("\\\\?\\D:\\x", "D:\\", "CDFS", "BACKUP", windows.DRIVE_CDROM))
        self.assertEqual(text, "dev+dvdrom:/?hint.volume_id=BACKUP#ns+iso9660:/x")

    def test_partial_cases(self):
        res, _ = build(VolumeInfo("\\\\?\\Z:\\x", "Z:\\", "NTFS", drive_type=windows.DRIVE_REMOTE))
        self.assertTrue(res.partial)
        res, _ = build(
            VolumeInfo("\\\\?\\C:\\x", "C:\\", "NTFS", drive_type=3, disk=None, disk_error="denied")
        )
        self.assertTrue(res.partial)
        res, text = build(
            VolumeInfo("\\\\?\\C:\\x", "C:\\", "NTFS", drive_type=3, disk=DiskInfo(bus_type=0x11, extents=2))
        )
        self.assertTrue(res.partial)
        self.assertEqual(text, "dev+nvme:/#dev+unknown:/#ns+ntfs:/x")
        res, text = build(
            VolumeInfo(
                "\\\\?\\C:\\x",
                "C:\\",
                "NTFS",
                drive_type=3,
                disk=DiskInfo(bus_type=0x11, extents=1, partition_style=2, has_partition=True),
            )
        )
        self.assertTrue(res.partial)
        self.assertEqual(text, "dev+nvme:/#dev+unknown:/#ns+ntfs:/x")


if __name__ == "__main__":
    unittest.main()
