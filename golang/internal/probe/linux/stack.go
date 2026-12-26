package linux

import (
	"errors"
	"fmt"
	"io"
	"strconv"
	"strings"

	"unipath/internal/gpt"
	"unipath/internal/grammar"
	"unipath/internal/mbr"
	"unipath/internal/probe"
)

const maxStackDepth = 16

// stackCtx carries what the device-stack walk needs.
type stackCtx struct {
	p     *Prober
	res   *probe.Result
	opts  probe.Options
	depth int // loop recursion depth
}

func (c *stackCtx) warn(format string, a ...any) { c.res.Warn(format, a...) }

// devChain returns the dev elements from the root device down to the block
// device major:minor. ok is false when the chain could not be completed; the
// returned elements are then the part that could be established (possibly none).
func (c *stackCtx) devChain(major, minor, level int) (grammar.Chain, bool) {
	e := &c.p.env
	if level > maxStackDepth {
		c.warn("device stack deeper than %d layers", maxStackDepth)
		return nil, false
	}
	sys, ok := e.sysDev(major, minor)
	if !ok {
		c.warn("block device %d:%d not found in sysfs", major, minor)
		return nil, false
	}
	name := sys[strings.LastIndex(sys, "/")+1:]
	udev := e.udevData(major, minor)

	if e.exists(sys + "/partition") {
		parentSys := sys[:strings.LastIndex(sys, "/")]
		parentName := parentSys[strings.LastIndex(parentSys, "/")+1:]
		pmaj, pmin, okp := e.readDevNum(parentSys + "/dev")
		if !okp {
			c.warn("cannot read device number of %s", parentName)
			return nil, false
		}
		parent, okParent := c.devChain(pmaj, pmin, level+1)
		el, okEl := c.partElement(sys, name, parentSys, parentName, udev)
		if !okEl {
			return probe.WithGap(parent), false
		}
		return append(parent, el), okParent
	}
	return c.diskChain(sys, name, udev, level)
}

// diskChain handles a node that is not a partition.
func (c *stackCtx) diskChain(sys, name string, udev map[string]string, level int) (grammar.Chain, bool) {
	e := &c.p.env
	switch {
	case strings.HasPrefix(name, "loop"):
		return c.loopChain(sys, name)
	case strings.HasPrefix(name, "dm-"):
		return c.dmChain(sys, name, level)
	case strings.HasPrefix(name, "md"):
		return c.mdChain(sys, name, udev, level)
	case strings.HasPrefix(name, "nbd"), strings.HasPrefix(name, "zram"), strings.HasPrefix(name, "ram"):
		c.warn("%s is a virtual block device with no backing object unipath can name", name)
		return nil, false
	}

	driver := classify(name, sys)
	el := grammar.Element{Type: "dev", Driver: driver}
	if driver == "disk" {
		c.warn("transport of %s is unknown, using the generic driver %q", name, driver)
	}
	if driver == "dvdrom" {
		if v := udev["ID_FS_LABEL"]; v != "" {
			el.AddFilter("hint.volume_id", v, "udev")
		}
		return grammar.Chain{el}, true
	}
	model, src := "", ""
	if v, ok := e.readFile(sys + "/device/model"); ok && v != "" {
		model, src = v, "sysfs"
	}
	if model == "" {
		if v := udev["ID_MODEL"]; v != "" {
			model, src = strings.ReplaceAll(v, "_", " "), "udev"
		}
	}
	if model != "" {
		el.AddFilter("hint.model", model, src)
	}
	serial, ssrc := "", ""
	for _, f := range []string{sys + "/device/serial", sys + "/serial"} {
		if v, ok := e.readFile(f); ok && v != "" {
			serial, ssrc = v, "sysfs"
			break
		}
	}
	if serial == "" {
		if v := udev["ID_SERIAL_SHORT"]; v != "" {
			serial, ssrc = v, "udev"
		}
	}
	if serial != "" {
		el.AddFilter("hint.serial", serial, ssrc)
	}
	return grammar.Chain{el}, true
}

// loopChain follows a loop device to the file backing it. The backing file's
// own chain (up to its ns element) comes first, because a raw image is just
// data (README section 2).
func (c *stackCtx) loopChain(sys, name string) (grammar.Chain, bool) {
	backing, ok := c.p.env.readFile(sys + "/loop/backing_file")
	if !ok || backing == "" {
		c.warn("%s has no backing file", name)
		return nil, false
	}
	if strings.HasSuffix(backing, " (deleted)") {
		c.warn("backing file of %s was deleted: %s", name, backing)
		return nil, false
	}
	if c.depth+1 > c.p.maxDepth() {
		c.warn("loop device nesting deeper than %d", c.p.maxDepth())
		return nil, false
	}
	sub := &probe.Result{}
	o := c.opts
	o.NoHash = true
	if err := c.p.resolve(sub, backing, c.depth+1, o); err != nil {
		c.warn("loop backing file %s: %v", backing, err)
		return nil, false
	}
	for _, d := range sub.Diags {
		c.res.Diags = append(c.res.Diags, probe.Diag{Level: d.Level, Msg: "loop backing file: " + d.Msg})
	}
	chain := sub.Elements
	if n := len(chain); n > 0 && chain[n-1].Type == "dat" {
		chain = chain[:n-1] // the dat carries only the size; the next element consumes the select
	}
	return chain, !sub.Partial
}

// slaves returns the major:minor of each underlying device of a dm or md node.
func (c *stackCtx) slaves(sys string) [][2]int {
	var out [][2]int
	for _, n := range c.p.env.readdir(sys + "/slaves") {
		if ma, mi, ok := c.p.env.readDevNum(sys + "/slaves/" + n + "/dev"); ok {
			out = append(out, [2]int{ma, mi})
		}
	}
	return out
}

// below walks the first underlying device; more than one makes the chain
// incomplete because a chain is linear.
func (c *stackCtx) below(sys, name string, level int) (grammar.Chain, bool) {
	sl := c.slaves(sys)
	if len(sl) == 0 {
		c.warn("%s has no underlying devices in sysfs", name)
		return nil, false
	}
	chain, ok := c.devChain(sl[0][0], sl[0][1], level+1)
	if len(sl) > 1 {
		c.warn("%s spans %d underlying devices; the chain follows only the first", name, len(sl))
		chain, ok = probe.WithGap(chain), false
	}
	return chain, ok
}

func (c *stackCtx) dmChain(sys, name string, level int) (grammar.Chain, bool) {
	e := &c.p.env
	uuid, _ := e.readFile(sys + "/dm/uuid")
	dmName, _ := e.readFile(sys + "/dm/name")
	below, ok := c.below(sys, name, level)

	var el grammar.Element
	switch {
	case strings.HasPrefix(uuid, "CRYPT-LUKS"):
		// CRYPT-LUKS2-<32 hex digits>-<name>
		parts := strings.SplitN(uuid, "-", 4)
		var u string
		if len(parts) >= 3 {
			u, _ = formatUUID(parts[2])
		}
		el = grammar.Element{Type: "dev", Driver: "luks"}
		if u != "" {
			el.AddFilter("id.uuid", u, "dm")
		} else {
			c.warn("cannot read the LUKS uuid of %s from %q", name, uuid)
			return probe.WithGap(below), false
		}
	case strings.HasPrefix(uuid, "LVM-"):
		rest := strings.TrimPrefix(uuid, "LVM-")
		el = grammar.Element{Type: "dev", Driver: "lvm"}
		if len(rest) < 64 {
			c.warn("cannot read the LVM uuid of %s from %q", name, uuid)
			return probe.WithGap(below), false
		}
		lv, _ := formatLVMUUID(rest[32:64])
		el.AddFilter("id.uuid", lv, "dm")
		if n, ok := splitLVMName(dmName); ok {
			el.AddFilter("id.name", n, "dm")
		}
	default:
		c.warn("device-mapper target of %s (uuid %q) is not LUKS or LVM", name, uuid)
		return probe.WithGap(below), false
	}
	return append(below, el), ok
}

func (c *stackCtx) mdChain(sys, name string, udev map[string]string, level int) (grammar.Chain, bool) {
	below, ok := c.below(sys, name, level)
	el := grammar.Element{Type: "dev", Driver: "md"}
	if u := udev["MD_UUID"]; u != "" {
		el.AddFilter("id.uuid", u, "udev")
	} else {
		c.warn("no array uuid for %s (no udev data)", name)
		return probe.WithGap(below), false
	}
	return append(below, el), ok
}

type tableInfo struct {
	scheme string // gpt or dos
	guid   string
	sig    uint32
	hasSig bool
}

// readTable reads the partition table from the parent disk node.
func (c *stackCtx) readTable(parentSys, parentName, partSys string) (tableInfo, error) {
	e := &c.p.env
	r, err := e.OpenDisk(parentName)
	if err != nil {
		return tableInfo{}, err
	}
	if cl, ok := r.(io.Closer); ok {
		defer cl.Close()
	}
	sector := 512
	if s, ok := e.readFile(parentSys + "/queue/logical_block_size"); ok {
		if v, err := strconv.Atoi(s); err == nil && v >= 512 {
			sector = v
		}
	}
	var diskBytes int64
	if s, ok := e.readFile(parentSys + "/size"); ok {
		if v, err := strconv.ParseInt(s, 10, 64); err == nil {
			diskBytes = v * 512 // sysfs size is always in 512 byte units
		}
	}
	var startLBA uint64
	if s, ok := e.readFile(partSys + "/start"); ok {
		if v, err := strconv.ParseUint(s, 10, 64); err == nil {
			startLBA = v * 512 / uint64(sector)
		}
	}
	idx := 0
	if s, ok := e.readFile(partSys + "/partition"); ok {
		idx, _ = strconv.Atoi(s)
	}
	if t, err := gpt.Parse(r, sector, diskBytes); err == nil {
		ent := t.Find(startLBA)
		if ent == nil {
			ent = t.ByIndex(idx)
		}
		ti := tableInfo{scheme: "gpt"}
		if ent != nil {
			ti.guid = ent.GUID
		}
		return ti, nil
	} else if !errors.Is(err, gpt.ErrNotGPT) {
		c.warn("GPT on %s is damaged: %v", parentName, err)
	}
	sec := make([]byte, 512)
	if _, err := r.ReadAt(sec, 0); err != nil {
		return tableInfo{}, err
	}
	m, err := mbr.Parse(sec)
	if err != nil {
		return tableInfo{}, err
	}
	return tableInfo{scheme: "dos", sig: m.Signature, hasSig: true}, nil
}

// partElement builds the dev+gpt or dev+mbr element for a partition node.
func (c *stackCtx) partElement(partSys, partName, parentSys, parentName string, udev map[string]string) (grammar.Element, bool) {
	e := &c.p.env
	idxStr, _ := e.readFile(partSys + "/partition")
	idx, err := strconv.Atoi(idxStr)
	if err != nil {
		c.warn("cannot read the partition number of %s", partName)
		return grammar.Element{}, false
	}
	ti := tableInfo{scheme: udev["ID_PART_ENTRY_SCHEME"], guid: strings.ToLower(udev["ID_PART_ENTRY_UUID"])}
	guidSrc := "udev"
	if v := udev["ID_PART_TABLE_UUID"]; ti.scheme == "dos" && v != "" {
		if n, err := strconv.ParseUint(v, 16, 32); err == nil {
			ti.sig, ti.hasSig = uint32(n), true
		}
	}
	if ti.scheme == "" || (ti.scheme == "gpt" && ti.guid == "") || (ti.scheme == "dos" && !ti.hasSig) {
		t, err := c.readTable(parentSys, parentName, partSys)
		if err != nil {
			if ti.scheme == "" {
				c.warn("partition table type of %s unknown: no udev data and cannot read the disk (%v)", partName, err)
				return grammar.Element{}, false
			}
			c.warn("cannot read the partition table of %s for the missing identifiers: %v", parentName, err)
		} else {
			ti, guidSrc = t, "gpt"
			if t.scheme != "gpt" {
				guidSrc = "mbr"
			}
		}
	}
	switch ti.scheme {
	case "gpt":
		el := grammar.Element{Type: "dev", Driver: "gpt"}
		if ti.guid != "" {
			el.AddFilter("id.guid", ti.guid, guidSrc)
		} else {
			c.warn("partition GUID of %s not available", partName)
		}
		el.AddFilter("id.index", strconv.Itoa(idx), "sysfs")
		return el, true
	case "dos":
		el := grammar.Element{Type: "dev", Driver: "mbr"}
		el.AddFilter("id.index", strconv.Itoa(idx), "sysfs")
		if ti.hasSig {
			el.AddFilter("hint.signature", fmt.Sprintf("%08x", ti.sig), guidSrc)
		}
		return el, true
	}
	c.warn("partition table scheme %q of %s is not supported", ti.scheme, parentName)
	return grammar.Element{}, false
}
