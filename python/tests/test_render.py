import unittest

from thirdparty.unipath import Anchor, Chain, Element, ElementType, Filter, Form, Param, dat, dev, native, ns


class RenderTest(unittest.TestCase):
    def test_readme_nvme_example(self):
        chain = Chain.of(
            dev("nvme", hint_serial="S64DNX0T123456", hint_model="Samsung SSD 980"),
            dev("gpt", id_index=2, id_guid="5e2a9a6c-1f08-4b7d-8c41-0d52aa77f19b"),
            ns("ext4", "/home/me/a.zip", is_mtime=1764323998, is_inode=1310725),
            dat(is_size=9120, is_hash={"sha256": "bb", "md5": "aa"}),
        )
        self.assertEqual(
            chain.render(Form.CANONICAL),
            "dev+nvme:/?hint.model=Samsung%20SSD%20980&hint.serial=S64DNX0T123456"
            "#dev+gpt:/?id.guid=5e2a9a6c-1f08-4b7d-8c41-0d52aa77f19b&id.index=2"
            "#ns+ext4:/home/me/a.zip?is.inode=1310725&is.mtime=1764323998"
            "#dat:/?is.hash=md5:::aa,sha256:::bb&is.size=9120",
        )
        self.assertEqual(
            chain.render(Form.BRIEF),
            "nvme:?hint.model=Samsung%20SSD%20980&hint.serial=S64DNX0T123456"
            "#gpt:?id.guid=5e2a9a6c-1f08-4b7d-8c41-0d52aa77f19b&id.index=2"
            "#ext4:/home/me/a.zip?is.inode=1310725&is.mtime=1764323998"
            "#dat:?is.hash=md5:aa,sha256:bb&is.size=9120",
        )

    def test_dvd_example_and_json_list(self):
        chain = Chain.of(
            dev("dvdrom", hint_disc_id="X", hint_volume_id="BACKUP_2019", id_session=1),
            ns("iso9660", "/archives/a.zip", is_view="joliet"),
        )
        self.assertEqual(
            chain.render(),
            "dev+dvdrom:/?hint.disc_id=X&hint.volume_id=BACKUP_2019&id.session=1#ns+iso9660:/archives/a.zip?is.view=joliet",
        )
        self.assertEqual(
            Chain.of(dev("dvdrom", id_session=1), ns("iso9660", "/archives/a.zip")).to_json_list(Form.BRIEF),
            ["dvdrom:?id.session=1", "iso9660:/archives/a.zip"],
        )

    def test_name_rules(self):
        cases = {
            "etc/passwd": "ns+tar:/etc/passwd",
            "/etc/passwd": "ns+tar://etc/passwd",
            "./etc/passwd": "ns+tar:/./etc/passwd",
            "": "ns+tar:/",
            "a#b?c'd": "ns+tar:/a%23b%3Fc%27d",
        }
        for name, want in cases.items():
            self.assertEqual(Element(ElementType.NS, "tar", name=name).render(), want)

    def test_builder_path_delimiter(self):
        self.assertEqual(ns("tar", "//etc/passwd").name, "/etc/passwd")
        self.assertEqual(ns("tar", "/etc/passwd").name, "etc/passwd")
        self.assertEqual(ns("tar", "etc/passwd").name, "etc/passwd")

    def test_native_element_and_key_escaping(self):
        element = Element(
            ElementType.NS, "https", native=True, authority="host.example.com", name="dl",
            native_keys=(Param("file", "a.zip"), Param("rev", "7"), Param("id.token", "abc"), Param("~x", "1"), Param("bare")),
            filters=(Filter("is.size", "48211"),),
        )  # fmt: skip
        self.assertEqual(
            element.render(),
            "https://host.example.com/dl?file=a.zip&rev=7&~id.token=abc&~~x=1&bare&is.size=48211",
        )
        self.assertEqual(native("s3", "bucket-x", "/odd?name.txt").render(), "s3://bucket-x/odd%3Fname.txt")

    def test_native_scheme_stays_under_own_name_in_brief(self):
        self.assertEqual(native("smb", "h", "/s/f").render(Form.BRIEF), "smb://h/s/f")

    def test_unregistered_driver_keeps_type_in_brief(self):
        self.assertEqual(
            ns("rar", "/b.txt", id_occurrence="last").render(Form.BRIEF), "ns+rar:/b.txt?id.occurrence=last"
        )
        # The registry knows zip and its default, so brief form drops both.
        self.assertEqual(ns("zip", "/b.txt", id_occurrence="last").render(Form.BRIEF), "zip:/b.txt")
        self.assertEqual(ns("zip", "/b.txt", id_occurrence="1").render(Form.BRIEF), "zip:/b.txt?id.occurrence=1")

    def test_filters_sorted_by_key_then_value(self):
        element = Element(
            ElementType.NS, "ext4", filters=(Filter("is.b", "2"), Filter("id.z", "9"), Filter("is.b", "1"))
        )
        self.assertEqual(element.render(), "ns+ext4:/?id.z=9&is.b=1&is.b=2")

    def test_anchor(self):
        anchor = Anchor("7f3a9c1e-4b2d-4c8e-9a51-2d6f0b8e13aa", "idx.example.com", "data/a.zip")
        chain = Chain.of(anchor, ns("zip", "/b.txt", id_occurrence="last"))
        self.assertEqual(
            str(chain),
            "unipath://7f3a9c1e-4b2d-4c8e-9a51-2d6f0b8e13aa.idx.example.com/data/a.zip#ns+zip:/b.txt?id.occurrence=last",
        )

    def test_filter_validation(self):
        with self.assertRaises(ValueError):
            Filter("size", "1")
        with self.assertRaises(ValueError):
            dev("gpt", index=2)
        with self.assertRaises(ValueError):
            dev("gpt", id_=2)

    def test_filter_source_not_part_of_equality(self):
        self.assertEqual(Filter("is.size", "1", "stat"), Filter("is.size", "1", "read"))

    def test_chain_is_immutable_and_hashable(self):
        a = Chain.of(dev("nvme"))
        b = a.append(dev("gpt", id_index=1))
        self.assertEqual(len(a), 1)
        self.assertEqual(len(b), 2)
        self.assertEqual(hash(a), hash(Chain.of(dev("nvme"))))
        self.assertEqual((a + b[1]), b)

    def test_to_dict(self):
        d = Chain.of(dev("nvme", hint_serial="S1"), dat(is_size=3)).to_dict()
        self.assertEqual(d["canonical"], "dev+nvme:/?hint.serial=S1#dat:/?is.size=3")
        self.assertEqual(d["elements"][0]["filters"], [{"key": "hint.serial", "value": "S1"}])

    def test_identity_fields_use_only_the_primary_key(self):
        e = dev("gpt", id_guid="g", id_index=2)
        self.assertEqual(e.identity_fields()[-1], (("id.guid", "g"),))

    def test_identity_without_the_primary_key_is_an_error(self):
        for element in (dev("gpt", id_index=1), dev("lvm", id_name="vg/lv"), dev("unknown")):
            with self.assertRaises(ValueError):
                element.identity_fields()
        self.assertEqual(dev("mbr", id_index=1).identity_fields()[-1], (("id.index", "1"),))


if __name__ == "__main__":
    unittest.main()
