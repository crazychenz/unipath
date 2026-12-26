"""Prints what is wrong with each unipath."""
import sys

from thirdparty.unipath import ParseError, parse_chain

for text in sys.argv[1:]:
    print(text)
    try:
        problems = parse_chain(text).validate()
    except ParseError as error:
        print("   can't be read:", error.message)
        continue
    for p in problems:
        print("   step %d, %s: %s" % (p.index + 1, p.severity, p.message))
    if not problems:
        print("   fine")
