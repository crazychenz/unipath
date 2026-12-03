package registry

import (
	"testing"
	"time"
)

func TestTimeEncoding(t *testing.T) {
	ts := time.Unix(1764323998, 500_000_000).UTC()
	if got := UnixSeconds.Encode(ts); got != "1764323998" {
		t.Error(got)
	}
	// Unix epoch is 116444736000000000 FILETIME ticks.
	if got := FileTime.Encode(time.Unix(0, 0)); got != "116444736000000000" {
		t.Error(got)
	}
	if got := FileTime.Encode(time.Unix(1, 100)); got != "116444736010000001" {
		t.Error(got)
	}
	if TimeFor("ntfs") != FileTime || TimeFor("ext4") != UnixSeconds || TimeFor("nope") != UnixSeconds {
		t.Error("TimeFor")
	}
}

func TestFSMapping(t *testing.T) {
	if n, ok := NSForLinuxFS("ntfs3"); n != "ntfs" || !ok {
		t.Error(n, ok)
	}
	if n, ok := NSForLinuxFS("fuse.sshfs"); n != "fuse.sshfs" || ok {
		t.Error(n, ok)
	}
	if n, ok := NSForWindowsFS("NTFS"); n != "ntfs" || !ok {
		t.Error(n, ok)
	}
	if n, ok := NSForLinuxFS("Weird FS!"); n != "weird-fs-" || ok {
		t.Error(n)
	}
}
