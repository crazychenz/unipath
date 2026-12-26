"""Builds one unipath out of pieces, and looks at it from several sides."""
from thirdparty.unipath import Chain, Form, dat, dev, ns

disk = Chain.of(dev("usb", hint_serial="AA0001"), dev("mbr", id_index=1))
letter = disk + ns("vfat", "/letter.txt") + dat(is_size=6)

print(letter)
print(letter.render(Form.BRIEF))
print(letter.dumps_json_list())
print(letter[-2].name, letter[-1].filter("is.size"))
