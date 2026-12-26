"""Makes the writer worse in one way at a time, and counts the shared examples that notice."""
import json
import os

from thirdparty.unipath import Element, Filter, Form, Param, encode, render

with open(os.environ["UNIPATH"] + "/testdata/corpus.json") as f:
    rows = json.load(f)


def differences():
    wrong = 0
    for r in rows:
        step = Element(r["type"], r["driver"], r["native"], r["authority"], r["name"],
                       [Param(*k) for k in r["native_keys"]], [Filter(*k) for k in r["filters"]])
        wrong += step.render() != r["canonical"] or step.render(Form.BRIEF) != r["brief"]
    return wrong


print("as it is:                 %3d of %d" % (differences(), len(rows)))
for what, module, name, worse in [
    ("' stays as it is:", encode, "PATH", encode.PATH | {ord("'")}),
    ("keys aren't sorted:", render, "_sort_key", lambda f: 0),
    ("~ is forgotten:", render, "_escape_native_key", lambda key: key),
]:
    good = getattr(module, name)
    setattr(module, name, worse)
    print("%-25s %3d" % (what, differences()))
    setattr(module, name, good)
