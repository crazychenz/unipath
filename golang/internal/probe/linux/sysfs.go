package linux

import (
	"io"
	"io/fs"
	"path"
	"regexp"
	"sort"
	"strconv"
	"strings"
)

// Env is everything the prober reads from the running system. Tests replace it.
type Env struct {
	// Sys is a file system rooted at "/" (names have no leading slash).
	Sys fs.FS
	// OpenDisk opens the device node /dev/<name> for reading.
	OpenDisk func(name string) (io.ReaderAt, error)
	// DevNumber returns the major and minor of a device node path, following symlinks.
	DevNumber func(devPath string) (major, minor int, err error)
}

func (e *Env) readFile(p string) (string, bool) {
	b, err := fs.ReadFile(e.Sys, strings.TrimPrefix(p, "/"))
	if err != nil {
		return "", false
	}
	return strings.TrimSpace(string(b)), true
}

func (e *Env) exists(p string) bool {
	_, err := fs.Stat(e.Sys, strings.TrimPrefix(p, "/"))
	return err == nil
}

func (e *Env) readdir(p string) []string {
	ents, err := fs.ReadDir(e.Sys, strings.TrimPrefix(p, "/"))
	if err != nil {
		return nil
	}
	var out []string
	for _, d := range ents {
		out = append(out, d.Name())
	}
	sort.Strings(out)
	return out
}

// sysDev resolves /sys/dev/block/MAJ:MIN to the node's sysfs directory.
func (e *Env) sysDev(major, minor int) (string, bool) {
	link := "/sys/dev/block/" + strconv.Itoa(major) + ":" + strconv.Itoa(minor)
	target, err := fs.ReadLink(e.Sys, strings.TrimPrefix(link, "/"))
	if err != nil {
		return "", false
	}
	return path.Clean(path.Join(path.Dir(link), target)), true
}

// udevData parses /run/udev/data/b<maj>:<min> (the E: property lines).
func (e *Env) udevData(major, minor int) map[string]string {
	m := map[string]string{}
	b, err := fs.ReadFile(e.Sys, "run/udev/data/b"+strconv.Itoa(major)+":"+strconv.Itoa(minor))
	if err != nil {
		return m
	}
	for _, line := range strings.Split(string(b), "\n") {
		if strings.HasPrefix(line, "E:") {
			if k, v, ok := strings.Cut(line[2:], "="); ok {
				m[k] = v
			}
		}
	}
	return m
}

func (e *Env) readDevNum(p string) (int, int, bool) {
	s, ok := e.readFile(p)
	if !ok {
		return 0, 0, false
	}
	a, b, ok := strings.Cut(s, ":")
	if !ok {
		return 0, 0, false
	}
	ma, err1 := strconv.Atoi(a)
	mi, err2 := strconv.Atoi(b)
	return ma, mi, err1 == nil && err2 == nil
}

var (
	reATA = regexp.MustCompile(`/ata\d+/`)
	reUSB = regexp.MustCompile(`/usb\d+/`)
)

// classify names the root-device driver for a whole-disk sysfs node.
func classify(name, sysPath string) string {
	switch {
	case strings.HasPrefix(name, "nvme"):
		return "nvme"
	case strings.HasPrefix(name, "sr"):
		return "dvdrom"
	case strings.HasPrefix(name, "mmcblk"):
		return "mmc"
	case strings.HasPrefix(name, "vd"):
		return "virtio"
	case reUSB.MatchString(sysPath + "/"):
		return "usb"
	case strings.Contains(sysPath, "/virtio"):
		return "virtio"
	case reATA.MatchString(sysPath + "/"):
		return "sata"
	case strings.HasPrefix(name, "sd"):
		return "scsi"
	}
	return "disk"
}

// formatUUID inserts hyphens into a 32 digit hex string (8-4-4-4-12).
func formatUUID(h string) (string, bool) {
	if len(h) != 32 {
		return "", false
	}
	return strings.ToLower(h[0:8] + "-" + h[8:12] + "-" + h[12:16] + "-" + h[16:20] + "-" + h[20:]), true
}

// formatLVMUUID formats a 32 character LVM UUID as 6-4-4-4-4-4-6.
func formatLVMUUID(s string) (string, bool) {
	if len(s) != 32 {
		return "", false
	}
	return s[0:6] + "-" + s[6:10] + "-" + s[10:14] + "-" + s[14:18] + "-" + s[18:22] + "-" + s[22:26] + "-" + s[26:], true
}

// splitLVMName splits a device-mapper name "vg-lv" into "vg/lv". Hyphens
// inside either name are doubled by device-mapper.
func splitLVMName(dm string) (string, bool) {
	const ph = "\x00"
	t := strings.ReplaceAll(dm, "--", ph)
	vg, lv, ok := strings.Cut(t, "-")
	if !ok || strings.Contains(lv, "-") {
		return "", false
	}
	return strings.ReplaceAll(vg, ph, "-") + "/" + strings.ReplaceAll(lv, ph, "-"), true
}
