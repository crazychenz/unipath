import io
import unittest

from tests.fixtures import gpt_disk, guid, mbr_sector
from thirdparty.unipath.partition import gpt, mbr

LINUX_FS = guid(0x0FC63DAF, 0x8483, 0x4772, bytes([0x8E, 0x79, 0x3D, 0x69, 0xD8, 0x47, 0x7D, 0xE4]))
G1 = guid(0x11111111, 1, 1, bytes([1]))
G2 = guid(0x5E2A9A6C, 0x1F08, 0x4B7D, bytes([0x8C, 0x41, 0x0D, 0x52, 0xAA, 0x77, 0xF1, 0x9B]))
PARTS = [(LINUX_FS, G1, 100, 1000, "one"), (LINUX_FS, G2, 2048, 4000, "second")]


def disk(**kwargs):
    return gpt_disk(512, 8192, guid(7, 7, 7), 128, PARTS, **kwargs)


class GptTest(unittest.TestCase):
    def test_guid_string(self):
        self.assertEqual(gpt.guid_string(G2), "5e2a9a6c-1f08-4b7d-8c41-0d52aa77f19b")

    def test_parse(self):
        table = gpt.parse(io.BytesIO(disk()), 512, 8192 * 512)
        self.assertFalse(table.used_backup)
        self.assertEqual([e.index for e in table.entries], [1, 2])
        self.assertEqual(table.find(2048).guid, "5e2a9a6c-1f08-4b7d-8c41-0d52aa77f19b")
        self.assertEqual(table.by_index(1).name, "one")
        self.assertIsNone(table.find(5))

    def test_larger_sectors(self):
        image = gpt_disk(4096, 1024, guid(7, 7, 7), 128, PARTS)
        self.assertEqual(len(gpt.parse(io.BytesIO(image), 4096, 0).entries), 2)

    def test_backup_used_when_primary_header_is_corrupt(self):
        table = gpt.parse(io.BytesIO(disk(corrupt_primary_header=True)), 512, 8192 * 512)
        self.assertTrue(table.used_backup)
        self.assertEqual(len(table.entries), 2)

    def test_backup_used_when_primary_entries_are_corrupt(self):
        table = gpt.parse(io.BytesIO(disk(corrupt_primary_entries=True)), 512, 0)
        self.assertTrue(table.used_backup)

    def test_corrupt_without_disk_size_is_an_error(self):
        with self.assertRaises(gpt.BadGPT):
            gpt.parse(io.BytesIO(disk(corrupt_primary_header=True)), 512, 0)

    def test_not_gpt(self):
        with self.assertRaises(gpt.NotGPT):
            gpt.parse(io.BytesIO(bytes(512 * 64)), 512, 0)

    def test_bad_sector_size(self):
        with self.assertRaises(gpt.BadGPT):
            gpt.parse(io.BytesIO(disk()), 300, 0)


class MbrTest(unittest.TestCase):
    def test_parse(self):
        table = mbr.parse(mbr_sector(0xDEADBEEF, [(0x83, 2048, 1000), (0, 0, 0), (0xEE, 1, 5)]))
        self.assertEqual(table.signature, 0xDEADBEEF)
        self.assertEqual([(e.index, e.type) for e in table.entries], [(1, 0x83), (3, 0xEE)])
        self.assertTrue(table.protective)
        self.assertEqual(table.find(2048).sectors, 1000)

    def test_errors(self):
        with self.assertRaises(mbr.NotMBR):
            mbr.parse(bytes(512))
        with self.assertRaises(ValueError):
            mbr.parse(bytes(100))


if __name__ == "__main__":
    unittest.main()
