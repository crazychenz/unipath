"""Two ways to put a name into a unipath. Only one of them is right."""
from thirdparty.unipath import Chain, native, ns, parse_chain

name = "report.zip#ns+zip:/letter.txt"  # a file name, picked by somebody else

glued = "file:/data/" + name
built = str(Chain.of(native("file", path="/data/" + name)))
for text in (glued, built):
    print(text)
    print("   steps:", len(parse_chain(text)))
