"""pparse selectors (PPARSE-DRAFT.md). Shared corpus: testdata/selectors.json, whose canonical and
brief strings were written by the Go renderer."""

import json
import os
import unittest

from thirdparty.unipath import Chain, Element, Filter, Form, Param, parse_chain, parse_element
from thirdparty.unipath import selectors

CORPUS = os.path.join(os.path.dirname(__file__), "..", "..", "testdata", "selectors.json")


def element(row):
    return Element(
        row["type"], row["driver"], row["native"], row["authority"], row["name"],
        tuple(Param(k, v) for k, v in row["native_keys"]),
        tuple(Filter(k, v) for k, v in row["filters"]),
    )  # fmt: skip


class SelectorCorpus(unittest.TestCase):
    def test_corpus(self):
        with open(CORPUS, encoding="utf-8") as f:
            rows = json.load(f)
        self.assertGreater(len(rows), 30)
        for i, row in enumerate(rows):
            with self.subTest(i=i, canonical=row["canonical"]):
                e = element(row)
                self.assertEqual(e.render(Form.CANONICAL), row["canonical"])
                self.assertEqual(e.render(Form.BRIEF), row["brief"])
                self.assertEqual(selectors.check_selector(e) is None, row["valid"])
                refs = [[r.key, r.kind, r.value] for r in selectors.references(e)]
                self.assertEqual(refs, row["refs"])
                # Both spellings parse back to the same element (filters come back sorted).
                want = Element(e.type, e.driver, e.native, e.authority, e.name, e.native_keys,
                               tuple(sorted(e.filters, key=lambda f: (f.key.encode(), f.value.encode()))))  # fmt: skip
                self.assertEqual(parse_element(row["canonical"], strict=False), want)
                self.assertEqual(parse_element(row["brief"], strict=False), want)

    def test_chain_validation_reports_selector_problems(self):
        ok = parse_chain("file:///a.bin#dat+slice:/?offset=4&length=8", strict=False)
        self.assertEqual([p for p in ok.validate() if p.severity == "error"], [])
        bad = parse_chain("file:///a.bin#dat+slice:/?offset=4", strict=False)
        self.assertTrue(any("offset and length" in p.message for p in bad.validate()))

    def test_absolute_reference_parses_as_a_chain(self):
        e = parse_element(
            "ns+safetensors-index:/w?id.shard=file%3A%2F%2F%2Fm%2Fa.safetensors", strict=False
        )
        (ref,) = selectors.references(e)
        self.assertEqual(ref.kind, "absolute")
        self.assertIsInstance(ref.chain, Chain)
        self.assertEqual(ref.chain[0].driver, "file")


if __name__ == "__main__":
    unittest.main()
