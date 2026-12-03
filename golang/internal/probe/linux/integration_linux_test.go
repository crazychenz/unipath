//go:build linux

package linux

import (
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"testing"

	"unipath/internal/probe"
)

func sh(t *testing.T, name string, args ...string) string {
	t.Helper()
	out, err := exec.Command(name, args...).CombinedOutput()
	if err != nil {
		t.Fatalf("%s %v: %v\n%s", name, args, err, out)
	}
	return strings.TrimSpace(string(out))
}

// TestIntegrationLoopExt4 runs against the real kernel: it formats a sparse
// file as ext4, attaches it to a loop device, mounts it and probes a file on
// it. It needs root plus losetup, mkfs.ext4 and mount, so it only runs when
// UNIPATH_INTEGRATION=1.
func TestIntegrationLoopExt4(t *testing.T) {
	if os.Getenv("UNIPATH_INTEGRATION") != "1" || os.Geteuid() != 0 {
		t.Skip("set UNIPATH_INTEGRATION=1 and run as root to enable")
	}
	dir := t.TempDir()
	img := filepath.Join(dir, "disk.img")
	f, err := os.Create(img)
	if err != nil {
		t.Fatal(err)
	}
	f.Truncate(64 << 20)
	f.Close()
	sh(t, "mkfs.ext4", "-q", img)
	loop := sh(t, "losetup", "--find", "--show", img)
	t.Cleanup(func() { exec.Command("losetup", "-d", loop).Run() })
	mnt := filepath.Join(dir, "mnt")
	os.Mkdir(mnt, 0o755)
	sh(t, "mount", loop, mnt)
	t.Cleanup(func() { exec.Command("umount", mnt).Run() })
	target := filepath.Join(mnt, "hello.txt")
	os.WriteFile(target, []byte("hello"), 0o644)

	res, err := New(probe.Options{Hash: []string{"sha256"}}).Probe(target)
	if err != nil {
		t.Fatal(err)
	}
	var names []string
	for _, e := range res.Elements {
		names = append(names, e.Type+"+"+e.Driver+":"+e.Name)
	}
	joined := strings.Join(names, " ")
	if !strings.Contains(joined, "ns+ext4:hello.txt") {
		t.Fatalf("no ext4 element for the file: %s (diags %+v)", joined, res.Diags)
	}
	foundImg := false
	for _, e := range res.Elements[:len(res.Elements)-2] {
		foundImg = foundImg || (e.Type == "ns" && strings.HasSuffix(e.Name, "disk.img"))
	}
	if !foundImg {
		t.Errorf("loop backing file disk.img missing from the chain: %s", joined)
	}
}
