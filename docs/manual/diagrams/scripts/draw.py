#!/usr/bin/env python3
"""Draws the pictures of this manual: python3 draw.py [--yannt DIR] [NAME ...]

The look is that of the pparse and yannt books, and so are the helpers: rpkit.py in the yannt repository, which is
looked for beside this one. The pictures themselves are kept, so this is only needed to change them."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
MANUAL = HERE.parents[1]
args = sys.argv[1:]
YANNT = Path(args[1]).resolve() if args[:1] == ["--yannt"] else MANUAL.parents[2] / "yannt"
names = args[2:] if args[:1] == ["--yannt"] else args
sys.path.insert(0, str(YANNT / "docs/notes/rust-plans/diagrams/scripts"))
from rpkit import *  # noqa: E402,F403

OUT = MANUAL / "diagrams"
PICTURES = {}


def picture(name, height, title, subtitle, desc):
    def wrap(f):
        def make():
            doc = Doc(W, height, title, desc, "unipath-" + name)
            bg, sh, ar, lb, co = layers(doc)
            frame(doc, bg, lb, title, subtitle)
            f(sh, ar, lb, co)
            write(doc, str(OUT / ("unipath-" + name + ".svg")))
        PICTURES[name] = make
        return f
    return wrap


def go(ar, x1, y1, x2, y2, **kw):
    ar.append(arrow(x1, y1, x2, y2, stroke=INK, sw=2.4, head="ink", **kw))


def note(lb, x, y, s, anchor="start", italic=False, size=14):
    lb.append(text(x, y, s, size=size, fill=INK_SOFT, anchor=anchor, italic=italic))


def closing(lb, y, s):
    note(lb, 480, y, s, "middle", True, 16)


@picture("layers", 590, "Where the letter in the image is",
         "Seven steps, each one inside of the one before.",
         "Nested boxes from the outside in: SSD, partition 2, encrypted container, logical volume, ext4 file system with the file "
         "backup.img, iso9660 file system with the file letter.txt, and its six bytes.")
def p_layers(sh, ar, lb, co):
    rows = [("raw", "dev+nvme", "an SSD, with its serial number"), ("raw", "dev+gpt", "its second partition"),
            ("raw", "dev+luks", "an encrypted container"), ("raw", "dev+lvm", "a logical volume, laptop/home"),
            ("machine", "ns+ext4", "a file system, and in it the file backup.img"),
            ("machine", "ns+iso9660", "a file system in that file, and in it letter.txt"), ("ok", "dat", "six bytes: hello, and a line end")]
    for i, (kind, scheme, what) in enumerate(rows):
        x, y = 40 + i * 24, 100 + i * 48
        fill, stroke, _ = KINDS[kind]
        sh.append(rect(x, y, 880 - 2 * i * 24, 440 - i * 62, fill if i == 6 else "#ffffff", stroke, rx=8))
        sh.append(rect(x, y, 880 - 2 * i * 24, 34, fill, stroke, rx=8))
        lb.append(mono(x + 14, y + 23, scheme, size=15, fill=INK, anchor="start"))
        lb.append(text(x + 150, y + 22, what, size=15, anchor="start"))
    closing(lb, 570, "A file path would only have told you the name in the sixth box.")


@picture("anatomy", 330, "One step", "Four parts, of which the last two may be empty.",
         "The step ns+ext4:/letter.txt?is.inode=1310725&is.mtime=1764323998 divided into type, driver, path and keys.")
def p_anatomy(sh, ar, lb, co):
    parts = [("ns", "machine", "type", ["what it", "gives"]), ("+", None, "", []), ("ext4", "machine", "driver", ["which", "kind"]),
             (":", None, "", []), ("/letter.txt", "ok", "path", ["which thing", "you want from it"]), ("?", None, "", []),
             ("is.inode=1310725", "derived", "key", ["a pair of a name", "and a value"]), ("&", None, "", []),
             ("is.mtime=1764323998", "derived", "another key", ["as many", "as you like"])]
    unit = 14.6
    x = 480 - (sum(len(p[0]) for p in parts) * unit + 8 * 10) / 2
    for s, kind, title, rows in parts:
        w = len(s) * unit
        if kind:
            fill, stroke, _ = KINDS[kind]
            sh.append(rect(x, 116, w, 50, fill, stroke, rx=6))
            cx = x + w / 2
            ar.append(line(cx, 168, cx, 196, INK_SOFT))
            lb.append(text(cx, 218, title, size=16, weight="bold"))
            for i, r in enumerate(rows):
                note(lb, cx, 240 + i * 19, r, "middle")
        lb.append(mono(x + w / 2, 148, s, size=20, fill=INK))
        x += w + 10
    closing(lb, 306, "The plus sign, the colon, the question mark and the ampersand only separate.")


@picture("types", 430, "What can follow what", "Each step takes something and gives something.",
         "A device can be read by a partition table, encryption or volume, which gives a device, or by a file system, which gives names. "
         "A name gives data. Data can go through a decompressor to data, through a partition table to a device, or through a file system or archive to names.")
def p_types(sh, ar, lb, co):
    for x, kind, title, rows in [(60, "raw", "dev", ["a device:", "blocks with numbers"]), (380, "machine", "ns", ["a namespace:", "things with names"]),
                                 (700, "ok", "dat", ["data:", "a row of bytes"])]:
        box(sh, lb, x, 200, 200, 90, kind, title, rows, title_size=19, top=30, ident=title)
    go(ar, 262, 232, 376, 232)
    note(lb, 320, 222, "file system", "middle")
    go(ar, 582, 232, 696, 232)
    note(lb, 640, 222, "pick a name", "middle")
    go(ar, 698, 268, 584, 268)
    note(lb, 640, 288, "archive,", "middle")
    note(lb, 640, 306, "file system", "middle")
    for cx, a in [(160, "partition table, encryption, volume"), (800, "decompressor, slice")]:
        ar.append(path("M %d 198 C %d 130, %d 130, %d 194" % (cx - 40, cx - 60, cx + 60, cx + 40), stroke=INK, sw=2.4, head="ink"))
        note(lb, cx, 132, a, "middle")
    ar.append(path("M 800 292 C 800 380, 160 380, 160 296", stroke=INK, sw=2.4, head="ink"))
    note(lb, 480, 378, "partition table in a disk image", "middle")
    closing(lb, 416, "Whatever comes next only has to say which of these arrows it is.")


@picture("keys", 560, "Are these the same?", "Two questions, in this order.",
         "Compare the addresses first. If they differ, the things are different. If one lacks the key that decides, unknown. If equal, compare "
         "the facts: none in common gives same, all equal gives corroborated, one unequal gives conflict.")
def p_keys(sh, ar, lb, co):
    box(sh, lb, 300, 100, 360, 84, "machine", "1. Are the addresses equal?", ["drivers, paths, native keys, id. keys"], top=36)
    go(ar, 300, 142, 236, 142)
    note(lb, 268, 132, "no", "middle")
    box(sh, lb, 40, 108, 192, 68, "lost", "different", ["whatever else agrees"])
    go(ar, 660, 142, 724, 142)
    note(lb, 692, 132, "?", "middle")
    box(sh, lb, 728, 108, 192, 68, "plain", "unknown", ["no id. key in common"])
    go(ar, 480, 186, 480, 256)
    note(lb, 492, 226, "yes")
    box(sh, lb, 300, 260, 360, 84, "derived", "2. Are the facts equal?", ["is. keys that both have"], top=36)
    for x, kind, title, row, why, x1 in [(40, "plain", "same", "and nothing to back it", "none in common", 340), (354, "ok", "corroborated", "the same, unchanged", "all are", 480),
                                         (668, "window", "conflict", "the same, but changed", "one isn\u2019t", 620)]:
        go(ar, x1, 346, x + 126, 426)
        box(sh, lb, x, 430, 252, 70, kind, title, [row], top=30)
        note(lb, *{40: (138, 378, why), 354: (490, 392, why), 668: (738, 392, why)}[x])
    closing(lb, 538, "hint. keys and cred. keys are never asked.")


@picture("handover", 500, "Two programs, one address", "The way from the disk to two numbers of a neural network.",
         "Ten steps. The first six, from the SSD to the archive file and its checksum, come from unipath resolve. The last four, gzip, "
         "tar, zip and safetensors, are followed by pparse, which starts at the file.")
def p_handover(sh, ar, lb, co):
    box(sh, lb, 40, 100, 420, 340, "band")
    box(sh, lb, 500, 100, 420, 340, "band")
    lb.append(text(60, 130, "unipath resolve", size=18, weight="bold", anchor="start"))
    note(lb, 440, 130, "asks the computer", "end")
    lb.append(text(520, 130, "pparse get", size=18, weight="bold", anchor="start"))
    note(lb, 900, 130, "reads the file", "end")
    left = [("raw", "dev+nvme", "the SSD"), ("raw", "dev+gpt", "its partition"), ("raw", "dev+luks", "decrypted"), ("raw", "dev+lvm", "the volume"),
            ("machine", "ns+ext4", "delivery.tar.gz")]
    for i, (kind, a, b) in enumerate(left):
        y = 148 + i * 42
        fill, stroke, _ = KINDS[kind]
        sh.append(rect(60, y, 380, 34, fill, stroke, rx=6))
        lb.append(mono(74, y + 23, a, size=15, fill=INK, anchor="start"))
        note(lb, 426, y + 22, b, "end", size=15)
    sh.append(rect(60, 372, 380, 50, OK_FILL, OK_STROKE, rx=6))
    lb.append(mono(74, 402, "dat", size=15, fill=INK, anchor="start"))
    note(lb, 426, 402, "303 bytes, with their checksum", "end", size=15)
    for i, (kind, a, b) in enumerate([("ok", "dat+gzip", "unpacked"), ("machine", "ns+tar", "release.zip"), ("machine", "ns+zip", "model.safetensors"),
                                      ("machine", "ns+safetensors", "bias, 8 bytes")]):
        y = 372 - i * 56
        fill, stroke, _ = KINDS[kind]
        sh.append(rect(520, y, 380, 50, fill, stroke, rx=6))
        lb.append(mono(534, y + 30, a, size=15, fill=INK, anchor="start"))
        note(lb, 886, y + 30, b, "end", size=15)
    go(ar, 442, 397, 516, 397)
    ar.append(arrow(30, 150, 30, 420, stroke=INK_SOFT))
    ar.append(arrow(930, 420, 930, 206, stroke=INK_SOFT))
    closing(lb, 476, "The file is where they meet, and the checksum says that it\u2019s the same one.")


@picture("tour", 650, "One request", "Six stops. Text is only made at the last.",
         "The path goes through the command, following links, the mount table, the device walk, and reading the facts, to rendering. If a "
         "device is a file, the walk goes back to the second stop with that file.")
def p_tour(sh, ar, lb, co):
    stops = [("machine", "1. The command", "resolve_cmd.py", "options in, exit status out"), ("raw", "2. Which file is it really?", "real_target", "follow links, look at the file"),
             ("raw", "3. Whose file is it?", "mountinfo.py", "find the mounted file system"), ("raw", "4. Down the devices", "stack.py, sysfs.py", "from the volume to the disk"),
             ("derived", "5. The facts", "finish, hash_file", "read it once for the checksum"), ("ok", "6. Writing it down", "render.py", "one spelling, one line")]
    gives = ["a path", "the real path, date, size, inode", "a device number, a path inside", "steps, complete or not", "a chain of objects"]
    for i, (kind, a, b, c) in enumerate(stops):
        y = 96 + i * 88
        fill, stroke, _ = KINDS[kind]
        sh.append(rect(300, y, 360, 56, fill, stroke, rx=8, dash="6 4" if i in (1, 2, 3) else None))
        lb.append(text(480, y + 24, a, size=16, weight="bold"))
        note(lb, 480, y + 44, c, "middle")
        lb.append(mono(284, y + 33, b, size=14, anchor="end"))
        if i < 5:
            go(ar, 480, y + 58, 480, y + 84)
            note(lb, 494, y + 76, gives[i])
    ar.append(path("M 662 388 C 800 388, 800 212, 666 212", stroke=INK, sw=2.4, dash="7 5", head="ink"))
    note(lb, 776, 296, "if the device")
    note(lb, 776, 315, "is really a file:")
    note(lb, 776, 334, "where is that?")
    closing(lb, 626, "Only stops 2 to 5 touch the computer. The first and the last are the same everywhere.")


@picture("stack", 560, "Down for the question, up with the answer", "The letter in home, on an encrypted disk.",
         "On the left, questions go down from the file system over dm-1, dm-0 and partition 2 to the SSD. On the right, the steps are added "
         "from the bottom up: nvme, gpt, luks, lvm, ext4.")
def p_stack(sh, ar, lb, co):
    levels = [("253:1", "dm-1, a logical volume", "dev+lvm", "4"), ("253:0", "dm-0, decrypted", "dev+luks", "3"),
              ("259:2", "nvme0n1p2, a partition", "dev+gpt", "2"), ("259:0", "nvme0n1, a disk", "dev+nvme", "1")]
    box(sh, lb, 300, 100, 360, 50, "machine", "ext4 is on device 253:1", [], top=31)
    for i, (num, what, step, n) in enumerate(levels):
        y = 196 + i * 78
        box(sh, lb, 80, y, 340, 50, "raw")
        lb.append(mono(96, y + 31, num, size=15, fill=INK, anchor="start"))
        note(lb, 404, y + 31, what, "end", size=15)
        box(sh, lb, 540, y, 340, 50, "ok")
        lb.append(mono(604, y + 31, step, size=16, fill=INK, anchor="start"))
        co.append(badge(570, y + 25, n))
        if i:
            go(ar, 250, y - 26, 250, y - 4)
            go(ar, 710, y - 4, 710, y - 26)
            note(lb, 262, y - 9, "what\u2019s under it?")
            note(lb, 722, y - 9, "add my step")
    go(ar, 340, 152, 270, 192)
    go(ar, 690, 192, 620, 154)
    go(ar, 422, 455, 536, 455)
    note(lb, 480, 440, "nothing", "middle")
    note(lb, 480, 476, "under it", "middle")
    closing(lb, 536, "With each step goes a yes or no: is everything below me known?")


@picture("text", 560, "Cut first, decode last", "The file a#b?.txt, on its way through the parser.",
         "The text ns+tar:/a%23b%3F.txt?is.size=6#dat:/ is cut at the hash sign, then at the question mark, then at ampersand and equals "
         "sign. Only then are the percent signs decoded, giving the name a#b?.txt.")
def p_text(sh, ar, lb, co):
    def cell(x, y, w, s, kind="plain"):
        fill, stroke, _ = KINDS[kind]
        sh.append(rect(x, y, w, 42, fill, stroke, rx=6))
        lb.append(mono(x + w / 2, y + 27, s, size=16, fill=INK))
    ys = [104, 194, 284, 374, 464]
    for y, a in zip(ys[1:], ["cut at #", "cut at : and ?", "cut at & and =", "decode each piece"]):
        go(ar, 480, y - 44, 480, y - 8)
        lb.append(text(496, y - 20, a, size=15, weight="bold", anchor="start"))
    cell(240, ys[0], 480, "ns+tar:/a%23b%3F.txt?is.size=6#dat:/")
    cell(200, ys[1], 400, "ns+tar:/a%23b%3F.txt?is.size=6")
    cell(640, ys[1], 120, "dat:/")
    cell(140, ys[2], 120, "ns+tar")
    cell(300, ys[2], 260, "/a%23b%3F.txt")
    cell(600, ys[2], 180, "is.size=6")
    cell(140, ys[3], 120, "ns, tar")
    cell(300, ys[3], 260, "a%23b%3F.txt")
    cell(600, ys[3], 110, "is.size")
    cell(730, ys[3], 50, "6")
    cell(140, ys[4], 120, "ns, tar", "ok")
    cell(300, ys[4], 260, "a#b?.txt", "ok")
    cell(600, ys[4], 110, "is.size", "ok")
    cell(730, ys[4], 50, "6", "ok")
    closing(lb, 540, "If it were decoded at the top, the first cut would go through the middle of the name.")


@picture("hash", 460, "A picture with a long exposure", "Look, read, look again.",
         "First size and date are asked for, then the file is read from beginning to end, then size and date are asked for again. If "
         "everything agrees the checksum is written down, else it is left out with a warning.")
def p_hash(sh, ar, lb, co):
    box(sh, lb, 40, 110, 190, 96, "raw", "Look", ["size and date", "of the open file"], top=34)
    box(sh, lb, 290, 110, 380, 96, "derived", "Read", ["from beginning to end", "seconds or minutes"], top=34)
    box(sh, lb, 730, 110, 190, 96, "raw", "Look again", ["size and date", "of the open file"], top=34)
    go(ar, 232, 158, 286, 158)
    go(ar, 672, 158, 726, 158)
    go(ar, 825, 208, 825, 250)
    note(lb, 480, 236, "Anybody may write to the file meanwhile.", "middle")
    box(sh, lb, 640, 254, 280, 56, "machine", "Is everything as it was?", [], top=34)
    go(ar, 700, 312, 560, 344)
    note(lb, 600, 318, "yes", "middle")
    go(ar, 825, 312, 825, 344)
    note(lb, 838, 334, "no")
    box(sh, lb, 330, 326, 226, 64, "ok", "checksum and size", ["about the same moment"])
    box(sh, lb, 700, 348, 220, 64, "lost", "no checksum", ["and a warning"])
    closing(lb, 444, "The bytes are counted while reading, and their number has to agree, too.")


@picture("parity", 520, "Who checks whom", "An arrow means \u201cis compared with\u201d.",
         "The grammar's examples and the shared examples in testdata are compared with Go, Python and Rust. Go and Python are also compared "
         "with each other, on the same made-up computers.")
def p_parity(sh, ar, lb, co):
    box(sh, lb, 300, 96, 360, 66, "ok", "The grammar: README.md", ["what is right, and examples for it"])
    box(sh, lb, 300, 208, 360, 66, "derived", "Shared examples: testdata", ["421 steps, 37 ranges and nodes"])
    go(ar, 480, 206, 480, 166)
    for x, t, rows in [(40, "Go", ["writes, resolves"]), (360, "Python", ["writes, reads, resolves"]), (680, "Rust", ["writes, reads"])]:
        box(sh, lb, x, 330, 240, 66, "machine", t, rows)
    go(ar, 180, 328, 330, 278)
    go(ar, 480, 328, 480, 278)
    go(ar, 780, 328, 630, 278)
    box(sh, lb, 120, 434, 400, 52, "raw", "the same made-up computers", [], top=32)
    ar.append(line(180, 398, 180, 432, INK, sw=2.4))
    ar.append(line(460, 398, 460, 432, INK, sw=2.4))
    note(lb, 536, 456, "Go and Python have to find the same")
    note(lb, 536, 475, "chain for the same file, byte for byte.")


if __name__ == "__main__":
    for name in names or PICTURES:
        PICTURES[name]()
