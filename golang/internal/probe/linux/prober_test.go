package linux

import (
	"bytes"
	"fmt"
	"io"
	"io/fs"
	"os"
	"path/filepath"
	"strconv"
	"strings"
	"testing"
	"testing/fstest"

	"unipath/internal/grammar"
	"unipath/internal/probe"
	"unipath/internal/registry"
	"unipath/internal/testfix"
)

// fake builds a fake /proc, /sys and /run tree.
type fake struct {
	fsys   fstest.MapFS
	mounts []string
	disks  map[string][]byte // /dev/<name> images
	devnum map[string][2]int
}

func newFake() *fake {
	return &fake{fsys: fstest.MapFS{}, disks: map[string][]byte{}, devnum: map[string][2]int{}}
}

func (f *fake) file(p, content string) { f.fsys[p] = &fstest.MapFile{Data: []byte(content)} }

// node registers a block device: its sysfs dir, its dev file and the /sys/dev/block link.
func (f *fake) node(maj, min int, sysdir string, attrs map[string]string) {
	f.fsys["sys/dev/block/"+fmt.Sprintf("%d:%d", maj, min)] = &fstest.MapFile{
		Data: []byte("../../" + strings.TrimPrefix(sysdir, "sys/")), Mode: fs.ModeSymlink}
	f.file(sysdir+"/dev", fmt.Sprintf("%d:%d\n", maj, min))
	for k, v := range attrs {
		f.file(sysdir+"/"+k, v+"\n")
	}
}

func (f *fake) udev(maj, min int, props map[string]string) {
	var b strings.Builder
	b.WriteString("S:disk/by-id/x\n")
	for k, v := range props {
		b.WriteString("E:" + k + "=" + v + "\n")
	}
	f.file(fmt.Sprintf("run/udev/data/b%d:%d", maj, min), b.String())
}

func (f *fake) mount(maj, min int, root, point, fstype, source, super string) {
	f.mounts = append(f.mounts, fmt.Sprintf("%d 1 %d:%d %s %s rw - %s %s %s",
		len(f.mounts)+30, maj, min, root, strings.ReplaceAll(point, " ", `\040`), fstype, source, super))
}

func (f *fake) env() Env {
	f.file("proc/self/mountinfo", strings.Join(f.mounts, "\n")+"\n")
	return Env{
		Sys: f.fsys,
		OpenDisk: func(name string) (io.ReaderAt, error) {
			if b, ok := f.disks[name]; ok {
				return bytes.NewReader(b), nil
			}
			return nil, os.ErrPermission
		},
		DevNumber: func(p string) (int, int, error) {
			if d, ok := f.devnum[p]; ok {
				return d[0], d[1], nil
			}
			return 0, 0, os.ErrNotExist
		},
	}
}

func opts() probe.Options {
	return probe.Options{Hash: []string{"sha256"}}
}

func probeFile(t *testing.T, f *fake, o probe.Options, target string) *probe.Result {
	t.Helper()
	res, err := NewWithEnv(o, f.env()).Probe(target)
	if err != nil {
		t.Fatal(err)
	}
	return res
}

func canon(r *probe.Result) string { return r.Elements.Render(grammar.Canonical, registry.Rules{}) }

func writeFile(t *testing.T, dir, name, content string) (string, os.FileInfo) {
	t.Helper()
	p := filepath.Join(dir, name)
	if err := os.WriteFile(p, []byte(content), 0o644); err != nil {
		t.Fatal(err)
	}
	fi, err := os.Stat(p)
	if err != nil {
		t.Fatal(err)
	}
	return p, fi
}

func facts(fi os.FileInfo, driver string) string {
	f := probe.FromFileInfo(fi)
	return "is.inode=" + strconv.FormatUint(f.Inode, 10) + "&is.mtime=" + registry.TimeFor(driver).Encode(f.MTime)
}

const helloSHA = "2cf24dba5fb0a30e26e83b2ac5b9e29e1b161e5c1fa7425e73043362938b9824"

const nvmeSys = "sys/devices/pci0000:00/0000:00:1d.0/0000:3d:00.0/nvme/nvme0/nvme0n1"

func addNVMe(f *fake) {
	f.node(259, 0, nvmeSys, map[string]string{"device/model": "Samsung SSD 980 ", "device/serial": "S64DNX0T123456"})
	f.node(259, 2, nvmeSys+"/nvme0n1p2", map[string]string{"partition": "2", "start": "2048"})
}

func TestNVMeGPTExt4WithUdev(t *testing.T) {
	dir := t.TempDir()
	target, fi := writeFile(t, dir, "a.txt", "hello")
	f := newFake()
	addNVMe(f)
	f.udev(259, 2, map[string]string{"ID_PART_ENTRY_SCHEME": "gpt", "ID_PART_ENTRY_UUID": "5E2A9A6C-1F08-4B7D-8C41-0D52AA77F19B"})
	f.mount(259, 2, "/", dir, "ext4", "/dev/nvme0n1p2", "rw")

	res := probeFile(t, f, opts(), target)
	want := "dev+nvme:/?hint.model=Samsung%20SSD%20980&hint.serial=S64DNX0T123456" +
		"#dev+gpt:/?id.guid=5e2a9a6c-1f08-4b7d-8c41-0d52aa77f19b&id.index=2" +
		"#ns+ext4:/a.txt?" + facts(fi, "ext4") +
		"#dat:/?is.hash=sha256:::" + helloSHA + "&is.size=5"
	if got := canon(res); got != want {
		t.Errorf("\n got %s\nwant %s", got, want)
	}
	if res.Partial {
		t.Error("unexpected partial")
	}
}

func TestGPTReadDirectlyWithoutUdev(t *testing.T) {
	dir := t.TempDir()
	target, _ := writeFile(t, dir, "a.txt", "hello")
	linuxFS := testfix.GUID(0x0fc63daf, 0x8483, 0x4772, [8]byte{0x8e, 0x79, 0x3d, 0x69, 0xd8, 0x47, 0x7d, 0xe4})
	g1 := testfix.GUID(0x11111111, 1, 1, [8]byte{1})
	g2 := testfix.GUID(0x5e2a9a6c, 0x1f08, 0x4b7d, [8]byte{0x8c, 0x41, 0x0d, 0x52, 0xaa, 0x77, 0xf1, 0x9b})
	f := newFake()
	addNVMe(f)
	f.file(nvmeSys+"/queue/logical_block_size", "512")
	f.file(nvmeSys+"/size", "8192")
	// Partition 2 starts at LBA 2048 (matched by start, not just by number).
	f.disks["nvme0n1"] = testfix.GPTDisk(512, 8192, testfix.GUID(7, 7, 7, [8]byte{}), 128, []testfix.Part{
		{TypeGUID: linuxFS, GUID: g1, FirstLBA: 100, LastLBA: 1000},
		{TypeGUID: linuxFS, GUID: g2, FirstLBA: 2048, LastLBA: 4000},
	})
	f.mount(259, 2, "/", dir, "ext4", "/dev/nvme0n1p2", "rw")
	res := probeFile(t, f, opts(), target)
	if got := canon(res); !strings.Contains(got, "#dev+gpt:/?id.guid=5e2a9a6c-1f08-4b7d-8c41-0d52aa77f19b&id.index=2#") {
		t.Errorf("got %s", got)
	}
}

func TestUnreadableDiskKeepsIndex(t *testing.T) {
	dir := t.TempDir()
	target, _ := writeFile(t, dir, "a.txt", "hello")
	f := newFake()
	addNVMe(f)
	f.udev(259, 2, map[string]string{"ID_PART_ENTRY_SCHEME": "gpt"}) // scheme known, GUID missing, disk unreadable
	f.mount(259, 2, "/", dir, "ext4", "/dev/nvme0n1p2", "rw")
	res := probeFile(t, f, opts(), target)
	if got := canon(res); !strings.Contains(got, "#dev+gpt:/?id.index=2#") {
		t.Errorf("got %s", got)
	}
	if !hasWarn(res, "cannot read the partition table") {
		t.Errorf("diags: %+v", res.Diags)
	}
}

func hasWarn(r *probe.Result, sub string) bool {
	for _, d := range r.Diags {
		if strings.Contains(d.Msg, sub) {
			return true
		}
	}
	return false
}

func TestMBROnSATA(t *testing.T) {
	dir := t.TempDir()
	target, _ := writeFile(t, dir, "a.txt", "hello")
	f := newFake()
	sys := "sys/devices/pci0000:00/0000:00:17.0/ata1/host0/target0:0:0/0:0:0:0/block/sda"
	f.node(8, 0, sys, map[string]string{"device/model": "WDC WD10EZEX", "device/serial": "WD-1"})
	f.node(8, 1, sys+"/sda1", map[string]string{"partition": "1"})
	f.udev(8, 1, map[string]string{"ID_PART_ENTRY_SCHEME": "dos", "ID_PART_TABLE_UUID": "0a1b2c3d"})
	f.mount(8, 1, "/", dir, "xfs", "/dev/sda1", "rw")
	res := probeFile(t, f, opts(), target)
	got := canon(res)
	if !strings.HasPrefix(got, "dev+sata:/?hint.model=WDC%20WD10EZEX&hint.serial=WD-1#dev+mbr:/?hint.signature=0a1b2c3d&id.index=1#ns+xfs:/a.txt?") {
		t.Errorf("got %s", got)
	}
}

func TestWholeDiskFilesystemOnUSB(t *testing.T) {
	dir := t.TempDir()
	target, _ := writeFile(t, dir, "a.txt", "hello")
	f := newFake()
	sys := "sys/devices/pci0000:00/0000:00:14.0/usb1/1-1/1-1:1.0/host6/target6:0:0/6:0:0:0/block/sdb"
	f.node(8, 16, sys, map[string]string{"device/model": "Flash Disk"})
	f.udev(8, 16, map[string]string{"ID_SERIAL_SHORT": "AA0001"})
	f.mount(8, 16, "/", dir, "vfat", "/dev/sdb", "rw")
	res := probeFile(t, f, opts(), target)
	if got := canon(res); !strings.HasPrefix(got, "dev+usb:/?hint.model=Flash%20Disk&hint.serial=AA0001#ns+vfat:/a.txt?") {
		t.Errorf("got %s", got)
	}
}

func TestLUKSAndLVMLayers(t *testing.T) {
	dir := t.TempDir()
	target, _ := writeFile(t, dir, "a.txt", "hello")
	f := newFake()
	addNVMe(f)
	f.udev(259, 2, map[string]string{"ID_PART_ENTRY_SCHEME": "gpt", "ID_PART_ENTRY_UUID": "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"})
	// dm-0: LUKS2 on the partition. dm-1: LVM LV "vg-main" on dm-0.
	f.node(253, 0, "sys/devices/virtual/block/dm-0", map[string]string{
		"dm/uuid": "CRYPT-LUKS2-0123456789abcdef0123456789abcdef-cryptroot", "dm/name": "cryptroot"})
	f.file("sys/devices/virtual/block/dm-0/slaves/nvme0n1p2/dev", "259:2\n")
	vg, lv := strings.Repeat("V", 32), "AbCdEfGhIjKlMnOpQrStUvWxYz012345"
	f.node(253, 1, "sys/devices/virtual/block/dm-1", map[string]string{
		"dm/uuid": "LVM-" + vg + lv, "dm/name": "my--vg-main"})
	f.file("sys/devices/virtual/block/dm-1/slaves/dm-0/dev", "253:0\n")
	f.mount(253, 1, "/", dir, "ext4", "/dev/mapper/my--vg-main", "rw")

	res := probeFile(t, f, opts(), target)
	got := canon(res)
	for _, w := range []string{
		"#dev+gpt:/?id.guid=aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee&id.index=2",
		"#dev+luks:/?id.uuid=01234567-89ab-cdef-0123-456789abcdef",
		"#dev+lvm:/?id.name=my-vg/main&id.uuid=AbCdEf-GhIj-KlMn-OpQr-StUv-WxYz-012345#ns+ext4:/a.txt?",
	} {
		if !strings.Contains(got, w) {
			t.Errorf("missing %s in\n%s", w, got)
		}
	}
	if res.Partial {
		t.Errorf("partial: %+v", res.Diags)
	}
}

func TestLVMSpanningTwoDevicesIsPartial(t *testing.T) {
	dir := t.TempDir()
	target, _ := writeFile(t, dir, "a.txt", "hello")
	f := newFake()
	addNVMe(f)
	f.udev(259, 2, map[string]string{"ID_PART_ENTRY_SCHEME": "gpt", "ID_PART_ENTRY_UUID": "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"})
	f.node(259, 3, nvmeSys+"/nvme0n1p3", map[string]string{"partition": "3"})
	f.udev(259, 3, map[string]string{"ID_PART_ENTRY_SCHEME": "gpt", "ID_PART_ENTRY_UUID": "bbbbbbbb-bbbb-cccc-dddd-eeeeeeeeeeee"})
	f.node(253, 0, "sys/devices/virtual/block/dm-0", map[string]string{
		"dm/uuid": "LVM-" + strings.Repeat("V", 32) + strings.Repeat("L", 32), "dm/name": "vg-lv"})
	f.file("sys/devices/virtual/block/dm-0/slaves/nvme0n1p2/dev", "259:2\n")
	f.file("sys/devices/virtual/block/dm-0/slaves/nvme0n1p3/dev", "259:3\n")
	f.mount(253, 0, "/", dir, "ext4", "/dev/mapper/vg-lv", "rw")
	res := probeFile(t, f, opts(), target)
	if !res.Partial || !hasWarn(res, "spans 2 underlying devices") || !strings.Contains(canon(res), "&id.index=2#dev+unknown:/#dev+lvm:/?") {
		t.Errorf("partial=%v diags=%+v", res.Partial, res.Diags)
	}
}

func TestPartitionOfUnknownKindLeavesAMark(t *testing.T) {
	dir := t.TempDir()
	target, _ := writeFile(t, dir, "a.txt", "hello")
	f := newFake()
	addNVMe(f)
	f.mount(259, 2, "/", dir, "ext4", "/dev/nvme0n1p2", "rw") // no udev data, and the disk is unreadable
	res := probeFile(t, f, opts(), target)
	if !res.Partial || !strings.Contains(canon(res), "S64DNX0T123456#dev+unknown:/#ns+ext4:/a.txt?") {
		t.Errorf("%v %s", res.Partial, canon(res))
	}
}

func TestMBRReadDirectlySaysSo(t *testing.T) {
	dir := t.TempDir()
	target, _ := writeFile(t, dir, "a.txt", "hello")
	f := newFake()
	addNVMe(f)
	sec := make([]byte, 512)
	copy(sec[440:], []byte{0x3d, 0x2c, 0x1b, 0x0a})
	sec[446+16+4] = 0x83
	copy(sec[446+16+8:], []byte{0, 8, 0, 0, 0xa0, 0x0f, 0, 0})
	sec[510], sec[511] = 0x55, 0xaa
	f.disks["nvme0n1"] = sec
	f.mount(259, 2, "/", dir, "ext4", "/dev/nvme0n1p2", "rw")
	res := probeFile(t, f, opts(), target)
	if !strings.Contains(canon(res), "#dev+mbr:/?hint.signature=0a1b2c3d&id.index=2#ns+ext4") || res.Partial {
		t.Fatalf("%v %s", res.Diags, canon(res))
	}
	for _, x := range res.Elements[1].Filters {
		if x.Key == "hint.signature" && x.Src != "mbr" {
			t.Errorf("source %q", x.Src)
		}
	}
}

func TestLoopDeviceOverFileOnPartition(t *testing.T) {
	dirA, dirB := t.TempDir(), t.TempDir()
	img, imgInfo := writeFile(t, dirA, "disk.img", "raw image bytes")
	target, fi := writeFile(t, dirB, "inner.txt", "hello")
	f := newFake()
	addNVMe(f)
	f.udev(259, 2, map[string]string{"ID_PART_ENTRY_SCHEME": "gpt", "ID_PART_ENTRY_UUID": "5e2a9a6c-1f08-4b7d-8c41-0d52aa77f19b"})
	f.mount(259, 2, "/", dirA, "ext4", "/dev/nvme0n1p2", "rw")
	loop := "sys/devices/virtual/block/loop0"
	f.node(7, 0, loop, map[string]string{"loop/backing_file": img})
	f.node(7, 1, loop+"/loop0p1", map[string]string{"partition": "1"})
	f.udev(7, 1, map[string]string{"ID_PART_ENTRY_SCHEME": "dos", "ID_PART_TABLE_UUID": "deadbeef"})
	f.mount(7, 1, "/", dirB, "ext4", "/dev/loop0p1", "rw")

	res := probeFile(t, f, opts(), target)
	got := canon(res)
	want := "#ns+ext4:/disk.img?" + facts(imgInfo, "ext4") +
		"#dev+mbr:/?hint.signature=deadbeef&id.index=1" +
		"#ns+ext4:/inner.txt?" + facts(fi, "ext4") +
		"#dat:/?is.hash=sha256:::" + helloSHA + "&is.size=5"
	if !strings.HasPrefix(got, "dev+nvme:/?") || !strings.Contains(got, want) {
		t.Errorf("got\n%s\nwant to contain\n%s", got, want)
	}
	if strings.Count(got, "#dat:") != 1 {
		t.Errorf("the backing file's dat tail must be dropped: %s", got)
	}
	if res.Partial {
		t.Errorf("partial: %+v", res.Diags)
	}
}

func TestLoopCycleIsCut(t *testing.T) {
	dir := t.TempDir()
	img, _ := writeFile(t, dir, "x.img", "data")
	target, _ := writeFile(t, dir, "y", "hello")
	f := newFake()
	f.node(7, 0, "sys/devices/virtual/block/loop0", map[string]string{"loop/backing_file": img})
	f.mount(7, 0, "/", dir, "ext4", "/dev/loop0", "rw") // the image lives on the file system it backs
	res := probeFile(t, f, probe.Options{Hash: []string{"sha256"}, MaxDepth: 3}, target)
	if !res.Partial || !hasWarn(res, "loop device nesting deeper than 3") {
		t.Errorf("partial=%v diags=%+v", res.Partial, res.Diags)
	}
}

func TestBtrfsSubvolumeAndBind(t *testing.T) {
	dir := t.TempDir()
	target, _ := writeFile(t, dir, "a.txt", "hello")
	f := newFake()
	addNVMe(f)
	f.udev(259, 2, map[string]string{"ID_PART_ENTRY_SCHEME": "gpt", "ID_PART_ENTRY_UUID": "5e2a9a6c-1f08-4b7d-8c41-0d52aa77f19b"})
	f.devnum["/dev/nvme0n1p2"] = [2]int{259, 2}
	f.mount(0, 45, "/@home", dir, "btrfs", "/dev/nvme0n1p2", "rw")
	res := probeFile(t, f, opts(), target)
	if got := canon(res); !strings.Contains(got, "#ns+btrfs:/@home/a.txt?") || res.Partial {
		t.Errorf("got %s partial=%v %+v", got, res.Partial, res.Diags)
	}
}

func TestTmpfsIsPartial(t *testing.T) {
	dir := t.TempDir()
	target, fi := writeFile(t, dir, "a.txt", "hello")
	f := newFake()
	f.mount(0, 50, "/", dir, "tmpfs", "tmpfs", "rw")
	res := probeFile(t, f, opts(), target)
	want := "ns+tmpfs:/a.txt?" + facts(fi, "tmpfs") + "#dat:/?is.hash=sha256:::" + helloSHA + "&is.size=5"
	if got := canon(res); got != want || !res.Partial {
		t.Errorf("got %s partial=%v", got, res.Partial)
	}
}

func TestNetworkMounts(t *testing.T) {
	dir := t.TempDir()
	target, _ := writeFile(t, dir, "sub.txt", "hello")
	f := newFake()
	f.mount(0, 60, "/", dir, "cifs", "//FileServer/share", "rw,username=bob,password=SECRET")
	res := probeFile(t, f, opts(), target)
	got := canon(res)
	if !strings.HasPrefix(got, "smb://fileserver/share/sub.txt?cred.user=bob&is.") || strings.Contains(got, "SECRET") || res.Partial {
		t.Errorf("got %s", got)
	}

	f = newFake()
	f.mount(0, 61, "/", dir, "nfs4", "nas.example.com:/export/data", "rw")
	res = probeFile(t, f, opts(), target)
	if got := canon(res); !strings.HasPrefix(got, "nfs://nas.example.com/export/data/sub.txt?is.") || res.Partial {
		t.Errorf("got %s", got)
	}
}

func TestDirectoryAndNoHash(t *testing.T) {
	dir := t.TempDir()
	target, _ := writeFile(t, dir, "a.txt", "hello")
	f := newFake()
	f.mount(0, 50, "/", dir, "tmpfs", "tmpfs", "rw")
	res := probeFile(t, f, opts(), dir)
	if got := canon(res); strings.Contains(got, "#dat:") || res.Kind != "dir" {
		t.Errorf("directory got %s kind=%s", got, res.Kind)
	}
	o := opts()
	o.NoHash = true
	res = probeFile(t, f, o, target)
	if got := canon(res); !strings.HasSuffix(got, "#dat:/?is.size=5") {
		t.Errorf("no-hash got %s", got)
	}
	o = opts()
	o.MaxBytes = 3
	res = probeFile(t, f, o, target)
	if got := canon(res); !strings.HasSuffix(got, "#dat:/?is.size=5") {
		t.Errorf("max-bytes got %s", got)
	}
}

func TestSymlinkFollowAndNoFollow(t *testing.T) {
	dir := t.TempDir()
	writeFile(t, dir, "real.txt", "hello")
	link := filepath.Join(dir, "link")
	if err := os.Symlink("real.txt", link); err != nil {
		t.Skip("symlinks unavailable")
	}
	f := newFake()
	f.mount(0, 50, "/", dir, "tmpfs", "tmpfs", "rw")
	if got := canon(probeFile(t, f, opts(), link)); !strings.Contains(got, "ns+tmpfs:/real.txt?") {
		t.Errorf("follow: %s", got)
	}
	o := opts()
	o.NoFollow = true
	got := canon(probeFile(t, f, o, link))
	if !strings.Contains(got, "ns+tmpfs:/link?") || strings.Contains(got, "#dat:") {
		t.Errorf("no-follow: %s", got)
	}
}

func TestMissingTargetIsAnError(t *testing.T) {
	f := newFake()
	f.mount(0, 50, "/", "/", "tmpfs", "tmpfs", "rw")
	if _, err := NewWithEnv(opts(), f.env()).Probe(filepath.Join(t.TempDir(), "nope")); err == nil {
		t.Error("expected an error")
	}
}
