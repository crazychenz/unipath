import hashlib
import os
import sys
import tempfile
import unittest

from tests.fixtures import TempDirCase
from thirdparty.unipath import Form, ResolveOptions, resolve_path
from thirdparty.unipath.model import ElementType


@unittest.skipUnless(sys.platform.startswith("linux"), "needs the Linux prober")
class RealSystemTest(TempDirCase):
    """Resolve a temporary file on the machine running the tests."""

    def make_dir(self):
        # Next to the sources, not in /tmp: /tmp is often a tmpfs, which has no device to name.
        tmp = tempfile.TemporaryDirectory(dir=os.path.dirname(os.path.abspath(__file__)))
        self.addCleanup(tmp.cleanup)
        return os.path.realpath(tmp.name)

    def test_regular_file(self):
        target = self.write_file(self.make_dir(), "a.txt", "hello world")
        res = resolve_path(target, ResolveOptions(hash=("sha256", "md5")))
        if res.partial:
            self.skipTest("the temporary directory is not on a device unipath can name: %s" % res.diags)
        ns, dat = res.elements[-2:]
        self.assertEqual(ns.type, ElementType.NS)
        self.assertTrue(target.endswith(ns.name))
        self.assertIsNotNone(ns.filter("is.inode"))
        self.assertIsNotNone(ns.filter("is.mtime"))
        self.assertEqual(dat.type, ElementType.DAT)
        digest = lambda name: hashlib.new(name, b"hello world").hexdigest()  # noqa: E731
        self.assertEqual(dat.filter("is.hash"), "md5:::%s,sha256:::%s" % (digest("md5"), digest("sha256")))
        self.assertEqual(dat.filter("is.size"), "11")
        self.assertEqual(res.kind, "file")
        self.assertEqual(res.chain.render(Form.CANONICAL).count("#"), len(res.elements) - 1)

    def test_directory_and_missing(self):
        d = self.make_dir()
        res = resolve_path(d)
        self.assertEqual(res.kind, "dir")
        self.assertNotIn("#dat:", res.chain.render())
        with self.assertRaises(OSError):
            resolve_path(d + "/missing")


if __name__ == "__main__":
    unittest.main()
