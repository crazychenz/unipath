"""Resolves a file while another program (played by this script) is writing to it."""
from thirdparty.unipath import Form, ResolveOptions, hashing, resolve_path

calculate = hashing.compute


def interrupted(stream, algorithms):
    result = calculate(stream, algorithms)
    with open("home/letter.txt", "a") as f:
        f.write("P.S.\n")
    return result



hashing.compute = interrupted
result = resolve_path("home/letter.txt", ResolveOptions(sysroot="pc"))
print(result.chain[-1].render(Form.BRIEF))
print([d.msg for d in result.diags])
