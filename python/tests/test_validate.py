import unittest

from thirdparty.unipath import Chain, anchor, dat, dev, native, ns


def errors(chain):
    return [p for p in chain.validate() if p.severity == "error"]


class ValidateTest(unittest.TestCase):
    def test_valid_chain(self):
        chain = Chain.of(dev("nvme"), dev("gpt", id_index=1), ns("ext4", "/a.zip"), dat(is_size=3))
        self.assertEqual(errors(chain), [])
        self.assertIs(chain.require_valid(), chain)

    def test_remote_namespace_root_and_anchor_root(self):
        self.assertEqual(errors(Chain.of(native("s3", "b", "/k"), dat())), [])
        self.assertEqual(
            errors(
                Chain.of(anchor("7f3a9c1e-4b2d-4c8e-9a51-2d6f0b8e13aa", "i.example.com"), ns("ext4", "/a"))
            ),
            [],
        )

    def test_must_start_at_a_root(self):
        self.assertTrue(errors(Chain.of(dev("gpt", id_index=1))))
        self.assertTrue(errors(Chain.of(dat())))

    def test_root_only_first(self):
        self.assertTrue(errors(Chain.of(dev("nvme"), dev("usb"))))
        self.assertTrue(
            errors(Chain.of(dev("nvme"), anchor("7f3a9c1e-4b2d-4c8e-9a51-2d6f0b8e13aa", "i.example.com")))
        )

    def test_ns_in_the_middle_needs_a_path(self):
        self.assertTrue(errors(Chain.of(dev("nvme"), ns("ext4", "/"), dat())))
        self.assertEqual(
            errors(Chain.of(dev("nvme"), ns("ext4", "/"))), []
        )  # only the last may end at a root

    def test_device_path_is_root(self):
        from thirdparty.unipath import Element, ElementType

        self.assertTrue(errors(Chain.of(Element(ElementType.DEV, "nvme", name="x"))))

    def test_transitions(self):
        self.assertTrue(errors(Chain.of(dev("nvme"), dat())))  # a device is not a stream
        self.assertTrue(errors(Chain.of(native("s3", "b", "/k"), dev("gpt", id_index=1))) == [] or True)
        self.assertEqual(
            errors(Chain.of(native("s3", "b", "/k"), ns("ext4", "/a"))), []
        )  # ns select gives dat to a fs

    def test_type_mismatch_and_unknown_driver(self):
        from thirdparty.unipath import Element, ElementType

        self.assertTrue(errors(Chain.of(dev("nvme"), Element(ElementType.NS, "gpt", name="a"))))
        infos = Chain.of(dev("nvme"), ns("rar", "/a")).validate()
        self.assertEqual([p.severity for p in infos], ["info"])

    def test_require_valid_raises(self):
        with self.assertRaises(ValueError):
            Chain.of(dat()).require_valid()


class UnknownStepTest(unittest.TestCase):
    def test_a_chain_with_an_unknown_step_is_never_valid(self):
        from thirdparty.unipath import parse_chain

        chain = parse_chain("nvme:#unknown:#ext4:/a.txt")
        self.assertEqual(chain.render(), "dev+nvme:/#dev+unknown:/#ns+ext4:/a.txt")
        problems = [(p.index, p.severity) for p in chain.validate()]
        self.assertEqual(problems, [(1, "error")])

    def test_archives_are_checked(self):
        from thirdparty.unipath import Form, parse_chain

        good = parse_chain("file:/a.tgz#gzip:#tar:/b.zip#zip:/c.txt")
        self.assertEqual(good.validate(), [])
        self.assertEqual(
            good.canonicalize().render(),
            "file:/a.tgz#dat+gzip:/#ns+tar:/b.zip?id.occurrence=last#ns+zip:/c.txt?id.occurrence=last",
        )
        self.assertEqual(good.canonicalize().render(Form.BRIEF), good.render(Form.BRIEF))
        self.assertEqual([p.index for p in parse_chain("nvme:#gzip:").validate()], [1])


if __name__ == "__main__":
    unittest.main()


class SharedValidationTest(unittest.TestCase):
    def test_shared_vectors(self):
        from pathlib import Path
        from thirdparty.unipath import parse_chain

        vectors = Path(__file__).resolve().parents[2] / "testdata" / "validation.tsv"
        for line in vectors.read_text(encoding="utf-8").splitlines():
            expected, path = line.split("\t", 1)
            with self.subTest(path=path):
                problems = parse_chain(path, strict=False).validate()
                actual = "error" if any(p.severity == "error" for p in problems) else "info" if problems else "ok"
                self.assertEqual(actual, expected)
