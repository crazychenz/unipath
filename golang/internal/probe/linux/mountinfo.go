// Package linux resolves a path to a unipath chain from /proc/self/mountinfo,
// sysfs, the udev database and (when readable) the partition table itself.
// Everything except env_linux.go is platform independent so it can be tested
// against generated fake /proc and /sys trees.
package linux

import (
	"bufio"
	"fmt"
	"io"
	"path"
	"strconv"
	"strings"
)

// Mount is one line of /proc/self/mountinfo.
type Mount struct {
	ID, Parent   int
	Major, Minor int
	Root, Point  string
	Opts         string
	FSType       string
	Source       string
	SuperOpts    string
}

// unescape decodes the \ooo octal escapes mountinfo uses for space, tab,
// newline and backslash.
func unescape(s string) string {
	if !strings.Contains(s, `\`) {
		return s
	}
	var b strings.Builder
	for i := 0; i < len(s); i++ {
		if s[i] == '\\' && i+3 < len(s) && isOct(s[i+1]) && isOct(s[i+2]) && isOct(s[i+3]) {
			v, _ := strconv.ParseUint(s[i+1:i+4], 8, 8)
			b.WriteByte(byte(v))
			i += 3
			continue
		}
		b.WriteByte(s[i])
	}
	return b.String()
}

func isOct(c byte) bool { return c >= '0' && c <= '7' }

// ParseMountinfo parses the contents of a mountinfo file. Malformed lines are skipped.
func ParseMountinfo(r io.Reader) ([]Mount, error) {
	var out []Mount
	sc := bufio.NewScanner(r)
	sc.Buffer(make([]byte, 64*1024), 1<<20)
	for sc.Scan() {
		f := strings.Fields(sc.Text())
		sep := -1
		for i, x := range f {
			if x == "-" {
				sep = i
				break
			}
		}
		if sep < 6 || len(f) < sep+3 {
			continue
		}
		var m Mount
		var err error
		if m.ID, err = strconv.Atoi(f[0]); err != nil {
			continue
		}
		m.Parent, _ = strconv.Atoi(f[1])
		if _, err := fmt.Sscanf(f[2], "%d:%d", &m.Major, &m.Minor); err != nil {
			continue
		}
		m.Root, m.Point, m.Opts = unescape(f[3]), unescape(f[4]), f[5]
		m.FSType, m.Source = f[sep+1], unescape(f[sep+2])
		if len(f) > sep+3 {
			m.SuperOpts = f[sep+3]
		}
		out = append(out, m)
	}
	return out, sc.Err()
}

// FindMount returns the mount holding realPath: the longest mount point that
// is a path-component prefix, and among equal ones the one listed last (the
// topmost when mounts are stacked).
func FindMount(ms []Mount, realPath string) (*Mount, bool) {
	realPath = path.Clean(realPath)
	best := -1
	for i, m := range ms {
		p := path.Clean(m.Point)
		if p != "/" && realPath != p && !strings.HasPrefix(realPath, p+"/") {
			continue
		}
		if best < 0 || len(p) >= len(path.Clean(ms[best].Point)) {
			best = i
		}
	}
	if best < 0 {
		return nil, false
	}
	return &ms[best], true
}

// NSPath computes the path inside the file system: the mount's root within the
// file system (non-empty for bind mounts and btrfs subvolumes) plus the part
// of realPath below the mount point. The result has no leading slash.
func NSPath(m *Mount, realPath string) string {
	p := path.Clean(m.Point)
	rel := strings.TrimPrefix(path.Clean(realPath), p)
	rel = strings.Trim(rel, "/")
	root := strings.Trim(m.Root, "/")
	switch {
	case root == "" && rel == "":
		return ""
	case root == "":
		return rel
	case rel == "":
		return root
	}
	return root + "/" + rel
}
