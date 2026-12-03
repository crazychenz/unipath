import unittest

from thirdparty.unipath import encode


class EncodeTest(unittest.TestCase):
    def test_unreserved_never_encoded_and_hex_upper(self):
        self.assertEqual(encode.encode("aZ09-._~", encode.PATH), "aZ09-._~")
        self.assertEqual(encode.encode("a bé", encode.PATH), "a%20b%C3%A9")

    def test_hash_and_quote_always_encoded(self):
        for charset in (encode.PATH, encode.QUERY, encode.AUTHORITY):
            self.assertEqual(encode.encode("#'", charset), "%23%27")

    def test_context_sets(self):
        self.assertEqual(encode.encode("a:b&c=d", encode.PATH), "a:b&c=d")  # NTFS streams keep ':'
        self.assertEqual(encode.encode("a&b=c", encode.QUERY), "a%26b%3Dc")
        self.assertEqual(encode.encode("?", encode.PATH), "%3F")

    def test_round_trip_and_raw_bytes(self):
        raw = "bad\udcff\udc80byte"  # surrogate escapes stand for invalid UTF-8
        text = encode.encode(raw, encode.PATH)
        self.assertEqual(text, "bad%FF%80byte")
        self.assertEqual(encode.decode(text), raw)

    def test_decode_errors(self):
        for bad in ("%", "%4", "%zz", "%+1"):
            with self.assertRaises(ValueError):
                encode.decode(bad)


if __name__ == "__main__":
    unittest.main()
