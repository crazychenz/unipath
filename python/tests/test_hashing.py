import hashlib
import io
import unittest
import zlib

from thirdparty.unipath import hashing

HELLO_SHA = "2cf24dba5fb0a30e26e83b2ac5b9e29e1b161e5c1fa7425e73043362938b9824"


class HashingTest(unittest.TestCase):
    def compute(self, data, algorithms=("sha256",)):
        return hashing.compute(io.BytesIO(data), algorithms)

    def test_known_vectors(self):
        result = self.compute(b"hello", ["crc32", "md5", "sha1", "sha256", "sha512"])
        self.assertEqual(result.sums["sha256"], HELLO_SHA)
        self.assertEqual(result.sums["md5"], "5d41402abc4b2a76b9719d911017c592")
        self.assertEqual(result.sums["crc32"], "3610a686")
        self.assertEqual(result.size, 5)

    def test_empty_and_larger_than_buffer(self):
        self.assertEqual(self.compute(b"").sums["sha256"], hashlib.sha256(b"").hexdigest())
        data = bytes(range(256)) * (hashing.BUFFER_SIZE // 256 * 2 + 3)
        result = self.compute(data, ["sha256", "crc32"])
        self.assertEqual(result.sums["sha256"], hashlib.sha256(data).hexdigest())
        self.assertEqual(result.sums["crc32"], "%08x" % (zlib.crc32(data) & 0xFFFFFFFF))
        self.assertEqual(result.size, len(data))

    def test_crc32_zero_padded(self):
        self.assertEqual(len(self.compute(b"\x00", ["crc32"]).sums["crc32"]), 8)

    def test_validate(self):
        self.assertEqual(hashing.validate(["SHA256", " md5", "sha256", ""]), ["md5", "sha256"])
        with self.assertRaises(ValueError):
            hashing.validate(["nope"])

    def test_formatting(self):
        self.assertEqual(hashing.format_hash({"sha256": "b", "md5": "a"}), "md5:::a,sha256:::b")
        entries = [hashing.HashEntry("sha256", "x", 10, 4), hashing.HashEntry("sha256", "y")]
        self.assertEqual(hashing.format_entries(entries), "sha256:::y,sha256:10:4:x")
        with self.assertRaises(ValueError):
            hashing.format_entries([hashing.HashEntry("md5", "a"), hashing.HashEntry("md5", "b")])

    def test_brief(self):
        self.assertEqual(hashing.brief_hash("md5:::a,sha256:10:4:x"), "md5:a,sha256:10:4:x")
        self.assertEqual(hashing.expand_brief_hash("md5:a"), "md5:::a")


if __name__ == "__main__":
    unittest.main()
