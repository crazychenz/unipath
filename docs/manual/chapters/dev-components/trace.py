"""Resolves one path, and prints which functions of the package were called on the way. Usage: trace.py FILE"""
import sys

from thirdparty.unipath import ResolveOptions, resolve_path

WATCHED = {"probe", "real_target", "parse", "find_mount", "ns_path", "mount_elements", "dev_chain", "dm_chain", "disk_chain",
           "loop_chain", "part_element", "finish", "hash_file"}
depth = 0


def watch(frame, event, _):
    global depth
    module = frame.f_globals.get("__name__", "")
    name = frame.f_code.co_name
    if module.startswith("thirdparty.unipath") and name in WATCHED:
        if event == "call":
            print("%-44s %s" % ("  " * depth + name, module.rsplit(".", 1)[-1] + ".py"))
        depth += {"call": 1, "return": -1}.get(event, 0)


sys.setprofile(watch)
result = resolve_path(sys.argv[1], ResolveOptions(sysroot="pc"))
sys.setprofile(None)
print(len(result.chain), "steps")
