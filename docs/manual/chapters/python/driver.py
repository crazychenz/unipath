"""Registers a driver for RAR files, and uses it."""
from thirdparty.unipath import Form, parse_chain
from thirdparty.unipath.registry import Driver, register_driver

register_driver(Driver("ns", "rar", input_types=("dat",),
                       defaults=(("id.occurrence", "last"),)))

chain = parse_chain("file:/a.rar#rar:/b.txt")
print(chain.canonicalize())
print(chain.canonicalize().render(Form.BRIEF))
print(chain.validate())
