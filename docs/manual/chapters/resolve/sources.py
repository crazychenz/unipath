"""Prints each fact in the output of `unipath resolve --json`, and where it came from."""
import json
import sys

for step in json.load(open(sys.argv[1]))[0]["elements"]:
    for fact in step.get("filters", ()):
        print("%-9s %-15s %-36s %s" % (step["scheme"], fact["key"], fact["value"][:32], fact["source"]))
