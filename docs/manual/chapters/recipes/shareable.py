"""Takes the signature out of a signed web address, and leaves the rest as it is."""
import sys
from dataclasses import replace

from thirdparty.unipath import Chain, parse_chain

first, *rest = parse_chain(sys.argv[1])
keys = [k for k in first.native_keys if not k.key.lower().startswith("x-amz-")]
print(Chain([replace(first, native_keys=keys), *rest]))
