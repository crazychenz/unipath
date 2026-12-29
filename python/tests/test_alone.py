"""This repository needs no other one beside it: neither for the programs nor for the manual."""

import re
import subprocess
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
# A path to one of the repositories that this one is developed with, or an import of what is in them.
OTHERS = re.compile(r"(?:\.\./|packages/)(?:pparse|yannt|docpub)\b|(?:from|import) thirdparty\.(?:pparse|yannt)\b|^\$ (?:pparse|yannt) ", re.M)


class AloneTests(unittest.TestCase):
    def test_no_path_leads_to_another_repository(self):
        # Notes and plans tell how things came about; nothing reads them.
        r = subprocess.run(["git", "-C", str(REPO), "ls-files", "-co", "--exclude-standard"], capture_output=True, text=True)
        if r.returncode:
            self.skipTest("not a git checkout")
        for name in r.stdout.splitlines():
            path = REPO / name
            if name.startswith(("docs/notes/", "docs/plans/")) or path == Path(__file__).resolve() or not path.is_file():
                continue
            found = OTHERS.search(path.read_bytes().decode("utf-8", "replace"))
            self.assertIsNone(found, "%s: %s" % (name, found and found[0]))

    def test_the_theme_is_here(self):
        manual = REPO / "docs/manual"
        for name in re.findall(r"^(?:print_)?theme: (\S+)$", (manual / "manifest.yml").read_text(), re.M):
            self.assertTrue((manual / name).resolve().is_relative_to(manual) and (manual / name).is_file(), name)


if __name__ == "__main__":
    unittest.main()
