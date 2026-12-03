//go:build !unix

package probe

import "os"

// On Windows the inode (file index) needs a handle, so the Windows prober
// supplies it itself.
func inodeOf(fi os.FileInfo) (uint64, bool) { return 0, false }
