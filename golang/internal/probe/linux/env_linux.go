//go:build linux

package linux

import (
	"io"
	"os"
	"path/filepath"

	"golang.org/x/sys/unix"

	"unipath/internal/probe"
)

// New builds a prober over the running system. SysRoot (if set) prefixes
// every /proc, /sys, /run and /dev read, for tests against a fake tree.
func New(o probe.Options) *Prober {
	root := o.SysRoot
	if root == "" {
		root = "/"
	}
	e := Env{
		Sys: os.DirFS(root),
		OpenDisk: func(name string) (io.ReaderAt, error) {
			return os.Open(filepath.Join(o.SysRoot, "dev", name))
		},
		DevNumber: func(p string) (int, int, error) {
			var st unix.Stat_t
			if err := unix.Stat(filepath.Join(o.SysRoot, p), &st); err != nil {
				return 0, 0, err
			}
			// Rdev's width differs between architectures; unix.Major/Minor take uint64.
			rdev := uint64(st.Rdev)
			return int(unix.Major(rdev)), int(unix.Minor(rdev)), nil
		},
	}
	return NewWithEnv(o, e)
}
