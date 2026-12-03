//go:build unix

package probe

import (
	"os"
	"syscall"
)

func inodeOf(fi os.FileInfo) (uint64, bool) {
	if st, ok := fi.Sys().(*syscall.Stat_t); ok {
		return uint64(st.Ino), true // field width differs between architectures
	}
	return 0, false
}
