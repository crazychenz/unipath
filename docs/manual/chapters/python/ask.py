"""Resolves paths, and prints the first step and the trouble there was."""
import sys

from thirdparty.unipath import ResolveOptions, resolve_path

options = ResolveOptions(no_hash=True, sysroot="pc")
for path in sys.argv[1:]:
    result = resolve_path(path, options)
    warnings = [d for d in result.diags if d.level == "warn"]
    print(path, "begins at", result.chain[0].driver,
          "- partial:", result.partial, "- warnings:", len(warnings))
