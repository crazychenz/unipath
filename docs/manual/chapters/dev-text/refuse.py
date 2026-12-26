"""Tries to read each argument as a unipath, and prints why it can't be."""
import sys

from thirdparty.unipath import ParseError, parse_chain

for text in sys.argv[1:]:
    try:
        print("%-20r is fine" % text, parse_chain(text))
    except ParseError as error:
        print("%-20r %s" % (text, error.message))
