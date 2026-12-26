// Package registry is the tool's embedded subset of the unipath driver
// registry (README section 7): driver types, static filter defaults and the
// native timestamp encoding of each namespace driver.
package registry

import (
	"strconv"
	"strings"
	"time"
)

// TimeEnc is a driver's native timestamp encoding for is.mtime.
type TimeEnc int

const (
	UnixSeconds TimeEnc = iota
	FileTime            // Windows FILETIME: 100 ns ticks since 1601-01-01 UTC
)

const filetimeEpochOffset = 11644473600 // seconds from 1601 to 1970

// Encode renders t in the driver's native integer form.
func (e TimeEnc) Encode(t time.Time) string {
	if e == FileTime {
		ticks := (uint64(t.Unix())+filetimeEpochOffset)*10_000_000 + uint64(t.Nanosecond()/100)
		return strconv.FormatUint(ticks, 10)
	}
	return strconv.FormatInt(t.Unix(), 10)
}

// Driver is one registry entry.
type Driver struct {
	Type     string // output type: dev or ns
	Name     string
	Time     TimeEnc
	Defaults map[string]string
	// Families are alternate-key families; the first key is the primary key.
	Families [][]string
	// References lists id.* keys whose values name another entity (PPARSE-DRAFT.md).
	References []string
}

// Unknown is the driver of dev+unknown: a step that is there and cannot be named.
const Unknown = "unknown"

var drivers = map[string]*Driver{}

func add(d Driver) { drivers[d.Type+"+"+d.Name] = &d }

func init() {
	for _, n := range []string{"nvme", "sata", "scsi", "usb", "virtio", "mmc", "dvdrom", "disk", "loop"} {
		add(Driver{Type: "dev", Name: n})
	}
	add(Driver{Type: "dev", Name: "gpt", Families: [][]string{{"guid", "index"}}})
	add(Driver{Type: "dev", Name: "mbr", Families: [][]string{{"index"}}})
	add(Driver{Type: "dev", Name: "luks", Families: [][]string{{"uuid"}}})
	add(Driver{Type: "dev", Name: "lvm", Families: [][]string{{"uuid", "name"}}})
	add(Driver{Type: "dev", Name: "md", Families: [][]string{{"uuid"}}})
	for _, n := range []string{"ext2", "ext3", "ext4", "xfs", "btrfs", "f2fs", "vfat", "exfat",
		"iso9660", "udf", "squashfs", "hfsplus", "jfs", "reiserfs", "bcachefs", "erofs", "refs"} {
		add(Driver{Type: "ns", Name: n, Time: UnixSeconds})
	}
	add(Driver{Type: "ns", Name: "ntfs", Time: FileTime})
	// Stands for a step that resolve could not name (README section 2).
	add(Driver{Type: "dev", Name: Unknown})
	// An archive may have a name twice: the last one is the default, as with a plain GNU tar extract.
	for _, n := range []string{"zip", "tar"} {
		add(Driver{Type: "ns", Name: n, Defaults: map[string]string{"id.occurrence": "last"}})
	}
	add(Driver{Type: "dat", Name: "gzip"})
	// pparse selectors (PPARSE-DRAFT.md): byte ranges, parse-tree nodes, named format parts.
	add(Driver{Type: "dat", Name: "slice"})
	add(Driver{Type: "ns", Name: "pparse"})
	for _, n := range []string{"safetensors", "gguf", "hdf5", "elf"} {
		add(Driver{Type: "ns", Name: n})
	}
	add(Driver{Type: "ns", Name: "safetensors-index", References: []string{"id.shard"}})
	for _, n := range []string{"smb", "nfs"} {
		add(Driver{Type: "ns", Name: n, Time: UnixSeconds})
	}
}

// Lookup finds a driver.
func Lookup(typ, name string) (*Driver, bool) {
	d, ok := drivers[typ+"+"+name]
	return d, ok
}

// TimeFor returns the timestamp encoding for an ns driver (unix seconds for unknown ones).
func TimeFor(name string) TimeEnc {
	if d, ok := drivers["ns+"+name]; ok {
		return d.Time
	}
	return UnixSeconds
}

// Rules implements grammar.Rules over the registry.
type Rules struct{}

func (Rules) SingleOutput(typ, driver string) bool {
	_, ok := Lookup(typ, driver)
	return ok
}

func (Rules) Default(typ, driver, key string) (string, bool) {
	d, ok := Lookup(typ, driver)
	if !ok {
		return "", false
	}
	v, ok := d.Defaults[key]
	return v, ok
}

// linuxFS maps a Linux file system type (mountinfo) to an ns driver name.
var linuxFS = map[string]string{
	"ext2": "ext2", "ext3": "ext3", "ext4": "ext4", "xfs": "xfs", "btrfs": "btrfs", "f2fs": "f2fs",
	"vfat": "vfat", "msdos": "vfat", "exfat": "exfat", "ntfs": "ntfs", "ntfs3": "ntfs", "iso9660": "iso9660",
	"udf": "udf", "squashfs": "squashfs", "hfsplus": "hfsplus", "jfs": "jfs", "reiserfs": "reiserfs",
	"bcachefs": "bcachefs", "erofs": "erofs",
}

// NSForLinuxFS maps a mountinfo fs type to an ns driver. known is false for
// types the registry does not define; the returned name is then the
// sanitized fs type itself.
func NSForLinuxFS(fstype string) (name string, known bool) {
	if n, ok := linuxFS[fstype]; ok {
		return n, true
	}
	return sanitize(fstype), false
}

var windowsFS = map[string]string{
	"NTFS": "ntfs", "FAT": "vfat", "FAT32": "vfat", "EXFAT": "exfat", "REFS": "refs", "CDFS": "iso9660", "UDF": "udf",
}

// NSForWindowsFS maps a GetVolumeInformation file system name to an ns driver.
func NSForWindowsFS(fsname string) (name string, known bool) {
	if n, ok := windowsFS[strings.ToUpper(fsname)]; ok {
		return n, true
	}
	return sanitize(fsname), false
}

// sanitize lower-cases a name and keeps only characters valid in a scheme.
func sanitize(s string) string {
	var b strings.Builder
	for _, r := range strings.ToLower(s) {
		switch {
		case r >= 'a' && r <= 'z', r >= '0' && r <= '9', r == '-', r == '.':
			b.WriteRune(r)
		default:
			b.WriteByte('-')
		}
	}
	if b.Len() == 0 {
		return "unknown"
	}
	return b.String()
}
