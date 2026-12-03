package linux

import (
	"strings"
	"testing"
)

const sample = `22 1 259:2 / / rw,relatime shared:1 - ext4 /dev/nvme0n1p2 rw,errors=remount-ro
30 22 259:1 / /boot/efi rw shared:2 - vfat /dev/nvme0n1p1 rw
31 22 0:45 /@home /home rw - btrfs /dev/nvme0n1p3 rw,subvol=/@home
32 22 8:17 / /mnt/my\040disk rw - ext4 /dev/sdb1 rw
33 22 0:50 / /mnt/my\040disk/inner rw - tmpfs tmpfs rw
bad line
`

func TestParseMountinfo(t *testing.T) {
	ms, err := ParseMountinfo(strings.NewReader(sample))
	if err != nil || len(ms) != 5 {
		t.Fatalf("%d mounts, err %v", len(ms), err)
	}
	if ms[0].Major != 259 || ms[0].Minor != 2 || ms[0].FSType != "ext4" || ms[0].Source != "/dev/nvme0n1p2" || ms[0].SuperOpts != "rw,errors=remount-ro" {
		t.Errorf("%+v", ms[0])
	}
	if ms[3].Point != "/mnt/my disk" {
		t.Errorf("escape: %q", ms[3].Point)
	}
	if ms[2].Root != "/@home" {
		t.Errorf("%+v", ms[2])
	}
}

func TestFindMountAndNSPath(t *testing.T) {
	ms, _ := ParseMountinfo(strings.NewReader(sample))
	cases := []struct {
		path, point, ns string
	}{
		{"/etc/passwd", "/", "etc/passwd"},
		{"/boot/efi/EFI/boot.efi", "/boot/efi", "EFI/boot.efi"},
		{"/boot/efiX/a", "/", "boot/efiX/a"}, // component boundary
		{"/home/me/a.txt", "/home", "@home/me/a.txt"},
		{"/mnt/my disk/f", "/mnt/my disk", "f"},
		{"/mnt/my disk/inner/g", "/mnt/my disk/inner", "g"},
		{"/boot/efi", "/boot/efi", ""},
	}
	for _, c := range cases {
		m, ok := FindMount(ms, c.path)
		if !ok || m.Point != c.point || NSPath(m, c.path) != c.ns {
			t.Errorf("%s -> %v %v %q", c.path, ok, m, c.ns)
		}
	}
	// A btrfs subvolume mounted at /home carries its root in the namespace path.
	ms2, _ := ParseMountinfo(strings.NewReader("1 0 0:45 /@home /home rw - btrfs /dev/x rw\n"))
	m, _ := FindMount(ms2, "/home/me/a.txt")
	if got := NSPath(m, "/home/me/a.txt"); got != "@home/me/a.txt" {
		t.Error(got)
	}
	if got := NSPath(m, "/home"); got != "@home" {
		t.Error(got)
	}
}

func TestStackedMountsLastWins(t *testing.T) {
	ms, _ := ParseMountinfo(strings.NewReader("1 0 8:1 / /m rw - ext4 /dev/a rw\n2 1 8:2 / /m rw - ext4 /dev/b rw\n"))
	m, _ := FindMount(ms, "/m/x")
	if m.Source != "/dev/b" {
		t.Error(m.Source)
	}
}

func TestSmallHelpers(t *testing.T) {
	if got, ok := splitLVMName("my--vg-lv--1"); !ok || got != "my-vg/lv-1" {
		t.Error(got, ok)
	}
	if _, ok := splitLVMName("novg"); ok {
		t.Error("accepted name with no separator")
	}
	if got, _ := formatUUID("0123456789ABCDEF0123456789abcdef"); got != "01234567-89ab-cdef-0123-456789abcdef" {
		t.Error(got)
	}
	cases := map[string][2]string{
		"nvme0n1": {"/sys/devices/pci/nvme/nvme0/nvme0n1", "nvme"},
		"sda":     {"/sys/devices/pci/ata2/host1/block/sda", "sata"},
		"sdb":     {"/sys/devices/pci/usb1/1-1/block/sdb", "usb"},
		"sdc":     {"/sys/devices/pci/host2/block/sdc", "scsi"},
		"vda":     {"/sys/devices/pci/virtio3/block/vda", "virtio"},
		"mmcblk0": {"/sys/devices/mmc_host/mmc0/block/mmcblk0", "mmc"},
		"sr0":     {"/sys/devices/pci/ata3/block/sr0", "dvdrom"},
		"xvda":    {"/sys/devices/vbd/block/xvda", "disk"},
	}
	for name, c := range cases {
		if got := classify(name, c[0]); got != c[1] {
			t.Errorf("%s: %s want %s", name, got, c[1])
		}
	}
}
