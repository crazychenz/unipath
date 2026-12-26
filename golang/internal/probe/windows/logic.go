// Package windows resolves a path to a unipath chain with the Win32 volume and
// disk APIs. The mapping logic in this file is platform independent so it can
// be tested on any host; the API calls live in winapi_windows.go.
package windows

import (
	"fmt"
	"strconv"
	"strings"

	"unipath/internal/gpt"
	"unipath/internal/grammar"
	"unipath/internal/probe"
	"unipath/internal/registry"
)

// Win32 constants the logic needs (kept here so this file builds everywhere).
const (
	driveRemote = 4
	driveCDROM  = 5

	styleMBR = 0
	styleGPT = 1
)

// DiskInfo is what the storage IOCTLs report about the disk under a volume.
type DiskInfo struct {
	BusType         uint32
	Vendor, Product string
	Serial          string
	PartitionStyle  uint32 // 0 MBR, 1 GPT, 2 RAW
	HasPartition    bool
	PartitionNumber uint32
	GPTID           [16]byte // partition GUID (GPT)
	MBRSignature    uint32
	Extents         int // number of disk extents the volume spans
}

// VolumeInfo is everything gathered about the volume holding a path.
type VolumeInfo struct {
	FinalPath  string // GetFinalPathNameByHandle result, e.g. \\?\C:\Users\a or \\?\UNC\host\share\x
	MountPoint string // GetVolumePathName result, e.g. C:\
	FSName     string // NTFS, FAT32, ...
	Label      string // volume label
	DriveType  uint32
	Disk       *DiskInfo // nil when the disk could not be queried
	DiskErr    string    // why Disk is nil, for diagnostics
}

// stripPrefix removes the \\?\ (or \\.\) device prefix.
func stripPrefix(p string) string {
	for _, pre := range []string{`\\?\`, `\\.\`} {
		if strings.HasPrefix(p, pre) {
			return p[len(pre):]
		}
	}
	return p
}

// ParseUNC splits \\?\UNC\host\share\rest (or \\host\share\rest).
func ParseUNC(p string) (host, share, rest string, ok bool) {
	s := stripPrefix(p)
	switch {
	case len(s) >= 4 && strings.EqualFold(s[:4], `UNC\`):
		s = s[4:]
	case strings.HasPrefix(p, `\\`) && !strings.HasPrefix(p, `\\?\`) && !strings.HasPrefix(p, `\\.\`):
		s = p[2:]
	default:
		return "", "", "", false
	}
	parts := strings.SplitN(s, `\`, 3)
	if len(parts) < 2 || parts[0] == "" || parts[1] == "" {
		return "", "", "", false
	}
	if len(parts) == 3 {
		rest = parts[2]
	}
	return parts[0], parts[1], rest, true
}

// NSPath returns the path inside the volume: the part of finalPath below
// mountPoint, with '\' converted to '/' and no leading slash. The drive letter
// is dropped. NTFS stream syntax (name:stream) stays in the path.
func NSPath(finalPath, mountPoint string) string {
	fp, mp := stripPrefix(finalPath), stripPrefix(mountPoint)
	if len(fp) >= len(mp) && strings.EqualFold(fp[:len(mp)], mp) {
		fp = fp[len(mp):]
	} else if len(fp) >= 2 && fp[1] == ':' { // fall back to dropping the drive letter
		fp = fp[2:]
	}
	fp = strings.Trim(fp, `\`)
	return strings.ReplaceAll(fp, `\`, "/")
}

// BusDriver maps STORAGE_BUS_TYPE to a root-device driver.
func BusDriver(bus uint32) (driver string, known bool) {
	switch bus {
	case 0x01, 0x0A: // SCSI, SAS
		return "scsi", true
	case 0x03, 0x0B, 0x02: // ATA, SATA, ATAPI
		return "sata", true
	case 0x07:
		return "usb", true
	case 0x0C, 0x0D: // SD, MMC
		return "mmc", true
	case 0x11:
		return "nvme", true
	}
	return "disk", false
}

// guidString formats the on-disk/in-memory GUID layout Windows uses.
func guidString(g [16]byte) string { return gpt.GUIDString(g[:]) }

// Build appends the elements for a volume to res: either a native smb element
// or the dev chain plus the ns element.
func Build(res *probe.Result, v VolumeInfo) {
	if host, share, rest, ok := ParseUNC(v.FinalPath); ok {
		name := share
		if rest != "" {
			name += "/" + strings.ReplaceAll(rest, `\`, "/")
		}
		res.Elements = append(res.Elements, grammar.Element{Type: "ns", Driver: "smb", Native: true, Authority: strings.ToLower(host), Name: name})
		return
	}

	driver, known := registry.NSForWindowsFS(v.FSName)
	if !known {
		res.Warn("file system %q is not in the registry", v.FSName)
	}
	ns := grammar.Element{Type: "ns", Driver: driver, Name: NSPath(v.FinalPath, v.MountPoint)}

	switch {
	case v.DriveType == driveCDROM:
		el := grammar.Element{Type: "dev", Driver: "dvdrom"}
		if v.Label != "" {
			el.AddFilter("hint.volume_id", v.Label, "volume")
		}
		res.Elements = append(res.Elements, el)
	case v.DriveType == driveRemote:
		res.Warn("remote drive %s is not a UNC path unipath understands", v.MountPoint)
		res.Partial = true
	case v.Disk == nil:
		res.Warn("cannot query the disk under %s: %s", v.MountPoint, v.DiskErr)
		res.Partial = true
	default:
		appendDisk(res, v.Disk)
	}
	res.Elements = append(res.Elements, ns)
}

func appendDisk(res *probe.Result, d *DiskInfo) {
	driver, known := BusDriver(d.BusType)
	if !known {
		res.Warn("storage bus type 0x%x is unknown, using the generic driver %q", d.BusType, driver)
	}
	root := grammar.Element{Type: "dev", Driver: driver}
	if m := strings.TrimSpace(d.Product); m != "" {
		root.AddFilter("hint.model", m, "ioctl")
	}
	if s := strings.TrimSpace(d.Serial); s != "" {
		root.AddFilter("hint.serial", s, "ioctl")
	}
	res.Elements = append(res.Elements, root)

	if d.Extents > 1 {
		res.Warn("volume spans %d disk extents; the chain follows only the first", d.Extents)
		res.Partial = true
	}
	if d.HasPartition { // else the file system is directly on the disk
		appendPartition(res, d)
	}
	if d.Extents > 1 {
		res.Elements = probe.WithGap(res.Elements)
	}
}

func appendPartition(res *probe.Result, d *DiskInfo) {
	switch d.PartitionStyle {
	case styleGPT:
		el := grammar.Element{Type: "dev", Driver: "gpt"}
		el.AddFilter("id.guid", guidString(d.GPTID), "ioctl")
		el.AddFilter("id.index", strconv.FormatUint(uint64(d.PartitionNumber), 10), "ioctl")
		res.Elements = append(res.Elements, el)
	case styleMBR:
		el := grammar.Element{Type: "dev", Driver: "mbr"}
		el.AddFilter("id.index", strconv.FormatUint(uint64(d.PartitionNumber), 10), "ioctl")
		el.AddFilter("hint.signature", fmt.Sprintf("%08x", d.MBRSignature), "ioctl")
		res.Elements = append(res.Elements, el)
	default:
		res.Warn("partition style %d is not supported", d.PartitionStyle)
		res.Partial = true
		res.Elements = probe.WithGap(res.Elements)
	}
}
