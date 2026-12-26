import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

import thirdparty.unipath
from thirdparty.unipath import Chain, Form, dev, ns, registry

PACKAGE_DIR = os.path.dirname(os.path.abspath(thirdparty.unipath.__file__))
THIRDPARTY_DIR = os.path.dirname(PACKAGE_DIR)


class NamespaceTest(unittest.TestCase):
    def test_thirdparty_is_a_namespace_package(self):
        # A thirdparty/__init__.py here would hide every other thirdparty.* distribution.
        self.assertFalse(os.path.exists(os.path.join(THIRDPARTY_DIR, "__init__.py")))
        self.assertTrue(os.path.exists(os.path.join(PACKAGE_DIR, "py.typed")))

    def test_coexists_with_another_thirdparty_package(self):
        with tempfile.TemporaryDirectory() as other:
            os.makedirs(os.path.join(other, "thirdparty", "other"))
            with open(os.path.join(other, "thirdparty", "other", "__init__.py"), "w") as handle:
                handle.write("NAME = 'other'\n")
            code = "import thirdparty.other, thirdparty.unipath; print(thirdparty.other.NAME, thirdparty.unipath.__version__)"
            path = os.pathsep.join([other, os.path.dirname(THIRDPARTY_DIR)])
            done = subprocess.run(
                [sys.executable, "-c", code],
                capture_output=True,
                text=True,
                env=dict(os.environ, PYTHONPATH=path),
            )
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertTrue(done.stdout.startswith("other "))

    def test_index_module_is_reserved(self):
        with self.assertRaises(NotImplementedError):
            import thirdparty.unipath.index  # noqa: F401


class RegistryPluginTest(unittest.TestCase):
    def test_register_driver_makes_brief_form_and_validation_work(self):
        from thirdparty.unipath import parse_chain

        registry.register_driver(registry.Driver("ns", "rar", input_types=("dat",)))
        try:
            chain = parse_chain("nvme:#ext4:/a.rar#rar:/b.txt")
            self.assertEqual(chain[2].driver, "rar")
            self.assertEqual(chain.render(), "dev+nvme:/#ns+ext4:/a.rar#ns+rar:/b.txt")
            self.assertEqual([p for p in chain.validate() if p.severity == "error"], [])
        finally:
            registry._drivers.pop(("ns", "rar"))

    def test_entry_point_group_is_loaded(self):
        extra = registry.Driver("dat", "brotli", input_types=("dat",))

        class FakeEntryPoint:
            def load(self):
                return lambda: [extra]

        class FakeEntryPoints(list):
            def select(self, group):
                return self if group == registry.ENTRY_POINT_GROUP else []

        with mock.patch.object(
            registry.importlib.metadata, "entry_points", lambda: FakeEntryPoints([FakeEntryPoint()])
        ):
            with mock.patch.object(registry, "_plugins_loaded", False):
                self.assertIs(registry.lookup("dat", "brotli"), extra)
        registry._drivers.pop(("dat", "brotli"), None)

    def test_canonicalize_writes_defaults(self):
        registry.register_driver(
            registry.Driver("ns", "rar", input_types=("dat",), defaults=(("id.occurrence", "last"),))
        )
        try:
            chain = Chain.of(dev("nvme"), ns("rar", "/b.txt"))
            self.assertEqual(chain.canonicalize()[1].render(), "ns+rar:/b.txt?id.occurrence=last")
            self.assertEqual(chain.canonicalize().render(), chain.canonicalize().canonicalize().render())
            brief = chain.canonicalize().render(Form.BRIEF)
            self.assertEqual(brief, "nvme:#rar:/b.txt")  # the default is dropped again in brief form
        finally:
            registry._drivers.pop(("ns", "rar"))


if __name__ == "__main__":
    unittest.main()
