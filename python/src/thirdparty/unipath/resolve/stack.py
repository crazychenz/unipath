"""Walk the block-device stack from a mount's device down to a root device
(Go: probe/linux/stack.go). Each function returns (elements, ok): ok is False when
the chain could not be completed, and the elements are then the part that could
be established (possibly none)."""

from __future__ import annotations

import dataclasses
from dataclasses import dataclass
from typing import Callable, Dict, List, Optional, Tuple

from thirdparty.unipath.model import Element, ElementType
from thirdparty.unipath.partition import gpt, mbr
from thirdparty.unipath.resolve import sysfs
from thirdparty.unipath.resolve.common import DEFAULT_MAX_DEPTH, ResolveOptions, ResolveResult, with_gap

MAX_STACK_DEPTH = 16

Chain = List[Element]


@dataclass
class _Table:
    """What we learned about the partition table a partition lives in."""

    scheme: str = ""  # "gpt" or "dos"
    guid: str = ""
    signature: int = 0
    has_signature: bool = False


def _dev(driver: str) -> Element:
    return Element(ElementType.DEV, driver)


class StackWalker:
    """Carries what the device-stack walk needs."""

    def __init__(
        self,
        env: sysfs.Env,
        res: ResolveResult,
        opts: ResolveOptions,
        depth: int,
        resolve_backing: Callable[[ResolveResult, str, int, ResolveOptions], None],
    ) -> None:
        self.env = env
        self.res = res
        self.opts = opts
        self.depth = depth  # loop recursion depth
        self._resolve_backing = resolve_backing

    def warn(self, msg: str) -> None:
        self.res.warn(msg)

    def max_depth(self) -> int:
        return self.opts.max_depth if self.opts.max_depth > 0 else DEFAULT_MAX_DEPTH

    # --- the walk ---

    def dev_chain(self, major: int, minor: int, level: int = 0) -> Tuple[Chain, bool]:
        """The dev elements from the root device down to the block device major:minor."""
        env = self.env
        if level > MAX_STACK_DEPTH:
            self.warn("device stack deeper than %d layers" % MAX_STACK_DEPTH)
            return [], False
        sys_path = env.sys_dev(major, minor)
        if sys_path is None:
            self.warn("block device %d:%d not found in sysfs" % (major, minor))
            return [], False
        name = sys_path[sys_path.rfind("/") + 1 :]
        udev = env.udev_data(major, minor)

        if env.exists(sys_path + "/partition"):
            parent_sys = sys_path[: sys_path.rfind("/")]
            parent_name = parent_sys[parent_sys.rfind("/") + 1 :]
            number = env.read_dev_num(parent_sys + "/dev")
            if number is None:
                self.warn("cannot read device number of %s" % parent_name)
                return [], False
            parent, parent_ok = self.dev_chain(number[0], number[1], level + 1)
            element = self.part_element(sys_path, name, parent_sys, parent_name, udev)
            if element is None:
                return with_gap(parent), False
            return parent + [element], parent_ok
        return self.disk_chain(sys_path, name, udev, level)

    def disk_chain(self, sys_path: str, name: str, udev: Dict[str, str], level: int) -> Tuple[Chain, bool]:
        """A node that is not a partition."""
        env = self.env
        if name.startswith("loop"):
            return self.loop_chain(sys_path, name)
        if name.startswith("dm-"):
            return self.dm_chain(sys_path, name, level)
        if name.startswith("md"):
            return self.md_chain(sys_path, name, udev, level)
        if name.startswith(("nbd", "zram", "ram")):
            self.warn("%s is a virtual block device with no backing object unipath can name" % name)
            return [], False

        driver = sysfs.classify(name, sys_path)
        element = _dev(driver)
        if driver == "disk":
            self.warn('transport of %s is unknown, using the generic driver "%s"' % (name, driver))
        if driver == "dvdrom":
            label = udev.get("ID_FS_LABEL", "")
            if label:
                element = element.with_filter("hint.volume_id", label, "udev")
            return [element], True

        model, source = "", ""
        value = env.read_file(sys_path + "/device/model")
        if value:
            model, source = value, "sysfs"
        if not model and udev.get("ID_MODEL"):
            model, source = udev["ID_MODEL"].replace("_", " "), "udev"
        if model:
            element = element.with_filter("hint.model", model, source)

        serial, serial_source = "", ""
        for attr in (sys_path + "/device/serial", sys_path + "/serial"):
            value = env.read_file(attr)
            if value:
                serial, serial_source = value, "sysfs"
                break
        if not serial and udev.get("ID_SERIAL_SHORT"):
            serial, serial_source = udev["ID_SERIAL_SHORT"], "udev"
        if serial:
            element = element.with_filter("hint.serial", serial, serial_source)
        return [element], True

    def loop_chain(self, sys_path: str, name: str) -> Tuple[Chain, bool]:
        """Follow a loop device to the file backing it. The backing file's own chain (up
        to its ns element) comes first, because a raw image is just data (README section 2)."""
        backing = self.env.read_file(sys_path + "/loop/backing_file")
        if not backing:
            self.warn("%s has no backing file" % name)
            return [], False
        if backing.endswith(" (deleted)"):
            self.warn("backing file of %s was deleted: %s" % (name, backing))
            return [], False
        if self.depth + 1 > self.max_depth():
            self.warn("loop device nesting deeper than %d" % self.max_depth())
            return [], False
        sub = ResolveResult()
        options = dataclasses.replace(self.opts, no_hash=True)
        try:
            self._resolve_backing(sub, backing, self.depth + 1, options)
        except Exception as err:  # noqa: BLE001 - any failure here is only a warning
            self.warn("loop backing file %s: %s" % (backing, err))
            return [], False
        for diag in sub.diags:
            self.res.diags.append(dataclasses.replace(diag, msg="loop backing file: " + diag.msg))
        chain = list(sub.elements)
        if chain and chain[-1].type is ElementType.DAT:
            chain.pop()  # the dat carries only the size; the next element consumes the select
        return chain, not sub.partial

    def slaves(self, sys_path: str) -> List[Tuple[int, int]]:
        """major:minor of each underlying device of a dm or md node."""
        out = []
        for entry in self.env.readdir(sys_path + "/slaves"):
            number = self.env.read_dev_num(sys_path + "/slaves/" + entry + "/dev")
            if number is not None:
                out.append(number)
        return out

    def below(self, sys_path: str, name: str, level: int) -> Tuple[Chain, bool]:
        """Walk the first underlying device; more than one makes the chain incomplete
        because a chain is linear."""
        slaves = self.slaves(sys_path)
        if not slaves:
            self.warn("%s has no underlying devices in sysfs" % name)
            return [], False
        chain, ok = self.dev_chain(slaves[0][0], slaves[0][1], level + 1)
        if len(slaves) > 1:
            self.warn(
                "%s spans %d underlying devices; the chain follows only the first" % (name, len(slaves))
            )
            chain, ok = with_gap(chain), False
        return chain, ok

    def dm_chain(self, sys_path: str, name: str, level: int) -> Tuple[Chain, bool]:
        env = self.env
        uuid = env.read_file(sys_path + "/dm/uuid") or ""
        dm_name = env.read_file(sys_path + "/dm/name") or ""
        below, ok = self.below(sys_path, name, level)

        if uuid.startswith("CRYPT-LUKS"):
            # CRYPT-LUKS2-<32 hex digits>-<name>
            parts = uuid.split("-", 3)
            formatted = sysfs.format_uuid(parts[2]) if len(parts) >= 3 else None
            if not formatted:
                self.warn('cannot read the LUKS uuid of %s from "%s"' % (name, uuid))
                return with_gap(below), False
            element = _dev("luks").with_filter("id.uuid", formatted, "dm")
        elif uuid.startswith("LVM-"):
            rest = uuid[len("LVM-") :]
            if len(rest) < 64:
                self.warn('cannot read the LVM uuid of %s from "%s"' % (name, uuid))
                return with_gap(below), False
            element = _dev("lvm").with_filter("id.uuid", sysfs.format_lvm_uuid(rest[32:64]) or "", "dm")
            vg_lv = sysfs.split_lvm_name(dm_name)
            if vg_lv:
                element = element.with_filter("id.name", vg_lv, "dm")
        else:
            self.warn('device-mapper target of %s (uuid "%s") is not LUKS or LVM' % (name, uuid))
            return with_gap(below), False
        return below + [element], ok

    def md_chain(self, sys_path: str, name: str, udev: Dict[str, str], level: int) -> Tuple[Chain, bool]:
        below, ok = self.below(sys_path, name, level)
        uuid = udev.get("MD_UUID", "")
        if not uuid:
            self.warn("no array uuid for %s (no udev data)" % name)
            return with_gap(below), False
        return below + [_dev("md").with_filter("id.uuid", uuid, "udev")], ok

    # --- partitions ---

    def read_table(self, parent_sys: str, parent_name: str, part_sys: str) -> _Table:
        """Read the partition table from the parent disk node. Raises OSError, gpt.BadGPT or mbr.NotMBR."""
        env = self.env
        disk = env.open_disk(parent_name)
        with disk:
            sector = 512
            text = env.read_file(parent_sys + "/queue/logical_block_size")
            if text and text.isdigit() and int(text) >= 512:
                sector = int(text)
            disk_bytes = 0
            text = env.read_file(parent_sys + "/size")
            if text and text.isdigit():
                disk_bytes = int(text) * 512  # sysfs size is always in 512 byte units
            start_lba = 0
            text = env.read_file(part_sys + "/start")
            if text and text.isdigit():
                start_lba = int(text) * 512 // sector
            index = 0
            text = env.read_file(part_sys + "/partition")
            if text and text.isdigit():
                index = int(text)
            try:
                table = gpt.parse(disk, sector, disk_bytes)
            except gpt.NotGPT:
                pass
            except gpt.BadGPT as err:
                self.warn("GPT on %s is damaged: %s" % (parent_name, err))
            else:
                entry = table.find(start_lba) or table.by_index(index)
                return _Table("gpt", entry.guid if entry else "")
            disk.seek(0)
            sector0 = disk.read(512)
        if len(sector0) < 512:
            raise OSError("short read of sector 0")
        parsed = mbr.parse(sector0)
        return _Table("dos", "", parsed.signature, True)

    def part_element(
        self, part_sys: str, part_name: str, parent_sys: str, parent_name: str, udev: Dict[str, str]
    ) -> Optional[Element]:
        """The dev+gpt or dev+mbr element for a partition node, or None."""
        env = self.env
        text = env.read_file(part_sys + "/partition") or ""
        if not text.isdigit():
            self.warn("cannot read the partition number of %s" % part_name)
            return None
        index = int(text)
        table = _Table(udev.get("ID_PART_ENTRY_SCHEME", ""), udev.get("ID_PART_ENTRY_UUID", "").lower())
        source = "udev"
        table_uuid = udev.get("ID_PART_TABLE_UUID", "")
        if table.scheme == "dos" and table_uuid:
            try:
                value = int(table_uuid, 16)
            except ValueError:
                value = -1
            if 0 <= value < 1 << 32:
                table.signature, table.has_signature = value, True
        if (
            table.scheme == ""
            or (table.scheme == "gpt" and table.guid == "")
            or (table.scheme == "dos" and not table.has_signature)
        ):
            try:
                table = self.read_table(parent_sys, parent_name, part_sys)
                source = "gpt" if table.scheme == "gpt" else "mbr"
            except (OSError, gpt.BadGPT, mbr.NotMBR, ValueError) as err:
                if table.scheme == "":
                    self.warn(
                        "partition table type of %s unknown: no udev data and cannot read the disk (%s)"
                        % (part_name, err)
                    )
                    return None
                self.warn(
                    "cannot read the partition table of %s for the missing identifiers: %s"
                    % (parent_name, err)
                )

        if table.scheme == "gpt":
            element = _dev("gpt")
            if table.guid:
                element = element.with_filter("id.guid", table.guid, source)
            else:
                self.warn("partition GUID of %s not available" % part_name)
            return element.with_filter("id.index", index, "sysfs")
        if table.scheme == "dos":
            element = _dev("mbr").with_filter("id.index", index, "sysfs")
            if table.has_signature:
                element = element.with_filter("hint.signature", "%08x" % table.signature, source)
            return element
        self.warn('partition table scheme "%s" of %s is not supported' % (table.scheme, parent_name))
        return None
