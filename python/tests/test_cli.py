import io
import json
import unittest

from thirdparty.unipath import __version__
from thirdparty.unipath.cli import main
from thirdparty.unipath.model import Element, ElementType
from thirdparty.unipath.resolve import ResolveResult


class FakeProber:
    def __init__(self, results):
        self.results = results

    def probe(self, path):
        if path in self.results:
            return self.results[path]
        raise OSError("no such file")


def sample(partial=False):
    nvme = Element(ElementType.DEV, "nvme").with_filter("hint.serial", "S1", "sysfs")
    ns = Element(ElementType.NS, "ext4", name="a.txt")
    dat = Element(ElementType.DAT).with_filter("is.hash", "sha256:::ab", "read")
    res = ResolveResult(input="x", real_path="/x", kind="file", elements=[nvme, ns, dat], partial=partial)
    res.warn("something is missing")
    res.info("fyi")
    return res


def run(args, results=None, command="resolve"):
    out, err = io.StringIO(), io.StringIO()
    seen = {}

    def make(options):
        seen["options"] = options
        return FakeProber(results or {})

    code = main(([command] if command else []) + args, out, err, make)
    return code, out.getvalue(), err.getvalue(), seen.get("options")


class CliTest(unittest.TestCase):
    def test_text_output_and_modes(self):
        results = {"x": sample()}
        code, out, err, _ = run(["x"], results)
        self.assertEqual(
            (code, out), (0, "dev+nvme:/?hint.serial=S1#ns+ext4:/a.txt#dat:/?is.hash=sha256:::ab\n")
        )
        self.assertIn("warn: something is missing", err)
        self.assertNotIn("fyi", err)
        _, out, err, _ = run(["--brief", "--verbose", "x"], results)
        self.assertEqual(out, "nvme:?hint.serial=S1#ext4:/a.txt#dat:?is.hash=sha256:ab\n")
        self.assertIn("fyi", err)
        _, out, _, _ = run(["--lines", "x"], results)
        self.assertEqual(len(out.splitlines()), 3)

    def test_flags_after_paths_and_combined_short_flags(self):
        code, out, _, _ = run(["x", "-bl"], {"x": sample()})
        self.assertEqual(out.splitlines()[0], "nvme:?hint.serial=S1")

    def test_double_dash_allows_dash_paths(self):
        code, out, err, _ = run(["--", "-weird"], {"-weird": sample()})
        self.assertEqual(code, 0, err)

    def test_options_are_passed_to_the_prober(self):
        _, _, _, options = run(
            ["--hash", "md5,sha1", "-P", "--max-bytes", "9", "--sysroot", "/fake", "x"], {"x": sample()}
        )
        self.assertEqual(
            (list(options.hash), options.no_follow, options.max_bytes, options.sysroot),
            (["md5", "sha1"], True, 9, "/fake"),
        )
        _, _, _, options = run(["-n", "x"], {"x": sample()})
        self.assertTrue(options.no_hash)

    def test_exit_status_precedence(self):
        results = {"ok": sample(), "part": sample(True)}
        self.assertEqual(run(["part"], results)[0], 2)
        self.assertEqual(run(["part", "missing"], results)[0], 1)
        self.assertEqual(run(["missing", "part"], results)[0], 1)
        self.assertEqual(run(["ok", "part"], results)[0], 2)
        code, _, err, _ = run(["part"], results)
        self.assertIn("partial", err)

    def test_strict_makes_warnings_errors(self):
        self.assertEqual(run(["--strict", "x"], {"x": sample()})[0], 1)

    def test_error_message(self):
        code, out, err, _ = run(["gone"])
        self.assertEqual((code, out), (1, ""))
        self.assertIn("unipath: gone: no such file", err)

    def test_usage_errors_return_1(self):
        for args in (
            ["--nope", "x"],
            ["--hash", "bogus", "x"],
            ["--hash", ",", "x"],
            ["--max-bytes", "abc", "x"],
            ["--br", "x"],
            [],
        ):
            code, out, err, _ = run(args, {"x": sample()})
            self.assertEqual(code, 1, args)
            self.assertEqual(out, "", args)
            self.assertTrue(err, args)

    def test_empty_hash_list_with_no_hash_is_fine(self):
        self.assertEqual(run(["-n", "--hash", ",", "x"], {"x": sample()})[0], 0)

    def test_help_goes_to_stdout(self):
        code, out, err, _ = run(["--help"])
        self.assertEqual((code, err), (0, ""))
        self.assertIn("usage: unipath resolve", out)
        self.assertIn("--no-follow", out)
        self.assertNotIn("sysroot", out)

    def test_json(self):
        code, out, _, _ = run(["--json", "x", "gone"], {"x": sample()})
        self.assertEqual(code, 1)
        data = json.loads(out)
        self.assertEqual(
            list(data[0]),
            ["input", "real_path", "kind", "complete", "canonical", "brief", "elements", "diagnostics"],
        )
        self.assertTrue(data[0]["complete"])
        self.assertEqual(data[0]["elements"][0]["scheme"], "dev+nvme")
        self.assertEqual(
            data[0]["elements"][0]["filters"], [{"key": "hint.serial", "value": "S1", "source": "sysfs"}]
        )
        self.assertNotIn("filters", data[0]["elements"][1])
        self.assertEqual(data[0]["diagnostics"][0], {"level": "warn", "msg": "something is missing"})
        self.assertEqual(data[1], {"input": "gone", "complete": False, "error": "no such file"})
        self.assertTrue(out.endswith("]\n"))
        self.assertIn('\n  {\n    "input": "x"', out)  # two-space indent

    def test_json_partial_and_not_ascii_escaped(self):
        res = sample(True)
        res.real_path = "/café/\udcff"
        data = json.loads(run(["-j", "x"], {"x": res})[1])
        self.assertFalse(data[0]["complete"])
        self.assertEqual(data[0]["real_path"], "/café/�")

    def test_top_level(self):
        code, out, err, _ = run([], command="")
        self.assertEqual((code, out), (1, ""))
        self.assertIn("commands:", err)
        self.assertEqual(run(["--version"], command="")[1], "unipath %s\n" % __version__)
        self.assertEqual(run(["-V"], command="")[0], 0)
        code, out, _, _ = run(["--help"], command="")
        self.assertEqual(code, 0)
        self.assertLess(out.index("index"), out.index("resolve"))  # sorted by name
        code, out, err, _ = run([], command="bogus")
        self.assertEqual(code, 1)
        self.assertIn("unknown command", err)

    def test_help_command(self):
        code, out, _, _ = run(["resolve"], command="help")
        self.assertEqual(code, 0)
        self.assertIn("usage: unipath resolve", out)
        self.assertEqual(run([], command="help")[0], 0)
        self.assertEqual(run(["bogus"], command="help")[0], 1)

    def test_index_is_a_stub(self):
        code, out, err, _ = run([], command="index")
        self.assertEqual((code, out), (1, ""))
        self.assertEqual(err, "unipath index: not implemented yet\n")
        self.assertEqual(run(["anything", "--flag"], command="index")[0], 1)
        code, out, err, _ = run(["--help"], command="index")
        self.assertEqual((code, err), (0, ""))
        self.assertIn("not implemented yet", out)
        self.assertIn("not implemented yet", run([], command="")[2])  # listed in the command table


if __name__ == "__main__":
    unittest.main()
