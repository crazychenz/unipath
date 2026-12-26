"""Says how two unipaths relate. Usage: compare.py FILE FILE, with one unipath in each"""
import sys

from thirdparty.unipath import parse_chain


def keys(step, prefix):
    return {f.key: f.value for f in step.filters if f.key.startswith(prefix)}


def address(step):
    return step.type, step.driver, step.authority, step.name, step.native_keys


def compare(one, other):
    if len(one) != len(other):
        return "different"
    agree, disagree, open_question = [], [], False
    for a, b in zip(one, other):
        if address(a) != address(b):
            return "different"
        ids, other_ids = keys(a, "id."), keys(b, "id.")
        shared = ids.keys() & other_ids.keys()
        if shared and all(ids[k] != other_ids[k] for k in shared):
            return "different"
        open_question |= bool(ids or other_ids) and not shared
        facts, other_facts = keys(a, "is."), keys(b, "is.")
        for k in sorted(facts.keys() & other_facts.keys()):
            (agree if facts[k] == other_facts[k] else disagree).append(k)
    if open_question:
        return "unknown"
    if disagree:
        return "conflict: " + ", ".join(disagree)
    return "corroborated: " + ", ".join(agree) if agree else "same"


if __name__ == "__main__":
    print(compare(*(parse_chain(open(name).read().strip()) for name in sys.argv[1:3])))
