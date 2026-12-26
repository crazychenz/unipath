"""Takes unipaths apart, and prints each step's type, driver, name and keys."""
import sys

from thirdparty.unipath import parse_chain

for text in sys.argv[1:]:
    for step in parse_chain(text):
        print("%-4s %-12s name=%r" % (step.type.value, step.driver or "-", step.name))
        for key in step.native_keys + step.filters:
            print("       %s = %s" % (key.key, key.value))
