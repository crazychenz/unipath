import json
import random
import unittest
import warnings

from thirdparty.unipath import (
    Chain, ElementType, Filter, Form, Param, ParseError,
    dat, dev, native, ns, parse_chain, parse_element, parse_elements, parse_json,
)  # fmt: skip

NVME = (
    "dev+nvme:/?hint.model=Samsung%20SSD%20980&hint.serial=S64DNX0T123456"
    "#dev+gpt:/?id.guid=5e2a9a6c-1f08-4b7d-8c41-0d52aa77f19b&id.index=2"
    "#ns+ext4:/home/me/a.zip?is.inode=1310725&is.mtime=1764323998"
    "#ns+zip:/docs/b.txt?id.occurrence=last"
    "#dat:/?is.hash=md5:::aa,sha256:::bb&is.size=9120"
)
S3 = (
    "s3://bucket-x/logs/a.gz?id.version=3HL4kqtJlcpXroDTDmJ&is.size=48211"
    "#dat+gzip:/#ns+tar:/var/log/syslog?id.occurrence=last#dat:/?is.size=9120"
)
HTTPS = "https://host.example.com/dl?file=a.zip&rev=7&~id.token=abc&is.size=48211#ns+zip:/b.txt?id.occurrence=last"
ANCHORED = "unipath://7f3a9c1e-4b2d-4c8e-9a51-2d6f0b8e13aa.idx.example.com/data/a.zip#ns+zip:/b.txt"


class ParseTest(unittest.TestCase):
    def test_readme_examples_round_trip_canonical(self):
        for text in (
            NVME,
            S3,
            HTTPS,
            ANCHORED,
            "ns+ntfs:/Users/a/doc.txt:Zone.Identifier",
            "ns+btrfs:/@home/me/a.txt",
        ):
            chain = parse_chain(text, strict=False)
            self.assertEqual(chain.render(Form.CANONICAL), text)

    def test_brief_form_round_trip(self):
        chain = parse_chain(NVME, strict=False)
        brief = chain.render(Form.BRIEF)
        self.assertIn("#gpt:", brief)
        self.assertIn("is.hash=md5:aa,sha256:bb", brief)
        self.assertIn("#zip:/docs/b.txt#", brief)  # the default id.occurrence=last is left out
        self.assertEqual(parse_chain(brief).canonicalize().render(), chain.render())

    def test_native_key_escape_and_structure(self):
        e = parse_element(
            "https://h.example.com/dl?file=a.zip&~id.token=abc&~~x=1&bare&is.size=1", strict=False
        )
        self.assertEqual(
            e.native_keys, (Param("file", "a.zip"), Param("id.token", "abc"), Param("~x", "1"), Param("bare"))
        )
        self.assertEqual(e.filters, (Filter("is.size", "1"),))

    def test_name_delimiter(self):
        self.assertEqual(parse_element("ns+tar:/etc/passwd").name, "etc/passwd")
        self.assertEqual(parse_element("ns+tar://etc/passwd").name, "/etc/passwd")
        self.assertEqual(parse_element("ns+tar:/./etc/passwd").name, "./etc/passwd")
        self.assertEqual(parse_element("ns+tar:/").name, "")
        self.assertEqual(parse_element("dvdrom:?id.session=1").name, "")

    def test_only_native_schemes_have_an_authority(self):
        self.assertEqual(
            parse_element("smb://Host/share/f").authority, "host"
        )  # smb codec lower-cases the host
        self.assertEqual(parse_element("ns+tar://host/x").authority, "")

    def test_brief_type_comes_from_the_registry(self):
        self.assertEqual(parse_element("nvme:").type, ElementType.DEV)
        self.assertEqual(parse_element("ext4:/a").type, ElementType.NS)
        self.assertEqual(parse_element("dat:?is.size=1").driver, "")

    def test_git_ssh_scheme_stays_whole(self):
        with warnings.catch_warnings(record=True):
            warnings.simplefilter("always")
            e = parse_element("git+ssh://host/repo", strict=False)
        self.assertEqual(e.driver, "git+ssh")
        self.assertTrue(e.native)

    def test_percent_normalization(self):
        e = parse_element("ns+ext4:/%61%2f%7e%e9?hint.x=%7e")
        self.assertEqual(e.render(), "ns+ext4:/a/~%E9?hint.x=~")  # %e9 is a raw byte, not valid UTF-8

    def test_json_and_elements_input(self):
        text = json.dumps(["dvdrom:?id.session=1", "iso9660:/archives/a.zip"])
        chain = parse_json(text)
        self.assertEqual(chain, parse_elements(["dvdrom:?id.session=1", "iso9660:/archives/a.zip"]))
        self.assertEqual(chain[0].filter("id.session"), "1")

    def test_errors(self):
        bad = [
            "", "nothing", "ns+tar:no-slash", "nvme:/?id.index", "ns+tar:/a%zz", "ns+tar:/a?&x",
            "bogus:/x", "ns:/x", "dev+:/", "ns+smb://h/s", "unipath://nope.example.com/x",
            "unipath://7f3a9c1e-4b2d-4c8e-9a51-2d6f0b8e13aa.bad_host/x",
            "unipath://7F3A9C1E-4B2D-4C8E-9A51-2D6F0B8E13AA.idx.example.com",
        ]  # fmt: skip
        for text in bad:
            with self.assertRaises(ParseError, msg=text):
                parse_chain(text)

    def test_error_names_the_element(self):
        with self.assertRaises(ParseError) as caught:
            parse_chain("nvme:#ns+tar:/a%zz")
        self.assertEqual(caught.exception.index, 1)

    def test_ambiguous_brief_driver(self):
        from thirdparty.unipath import registry

        registry.register_driver(registry.Driver("dat", "twin"))
        registry.register_driver(registry.Driver("ns", "twin"))
        try:
            with self.assertRaises(ParseError):
                parse_element("twin:/")
            self.assertEqual(parse_element("dat+twin:/").type, ElementType.DAT)
        finally:
            registry._drivers.pop(("dat", "twin"))
            registry._drivers.pop(("ns", "twin"))

    def test_brief_hash_is_expanded(self):
        self.assertEqual(parse_element("dat:?is.hash=sha256:abcd").filter("is.hash"), "sha256:::abcd")

    def test_round_trip_property(self):
        rng = random.Random(20261203)
        alphabet = "abc XYZ09-._~:/@#?&=%'é\udcff"
        ext = ["ext4", "xfs", "ntfs", "btrfs"]

        def text():
            return "".join(rng.choice(alphabet) for _ in range(rng.randint(0, 8)))

        def filters():
            out = {}
            for _ in range(rng.randint(0, 3)):
                out[rng.choice(["id_a", "is_b", "hint_c_d", "cred_e"])] = text()
            return dict(sorted(out.items()))  # parsed filters come back in sorted order

        for _ in range(300):
            items = [dev(rng.choice(["nvme", "usb", "sata"]), **filters())]
            for _ in range(rng.randint(0, 3)):
                kind = rng.choice(["dev", "ns", "native"])
                if kind == "dev":
                    items.append(dev(rng.choice(["gpt", "lvm", "luks"]), **filters()))
                elif kind == "ns":
                    items.append(ns(rng.choice(ext), "/" + text(), **filters()))
                else:
                    keys = [
                        Param(text() or "k", rng.choice([None, text()])) for _ in range(rng.randint(0, 2))
                    ]
                    items.append(native("nfs", "host.example.com", "/" + text(), keys, **filters()))
            items.append(dat(**filters()))
            chain = Chain(items)
            for form in (Form.CANONICAL, Form.BRIEF):
                self.assertEqual(parse_chain(chain.render(form)), chain, chain.render(form))


if __name__ == "__main__":
    unittest.main()
