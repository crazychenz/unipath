package windows

import (
	"strings"
	"testing"

	"unipath/internal/grammar"
	"unipath/internal/probe"
	"unipath/internal/registry"
)

func TestNSPath(t *testing.T) {
	cases := []struct{ final, mp, want string }{
		{`\\?\C:\Users\a\doc.txt`, `C:\`, "Users/a/doc.txt"},
		{`\\?\C:\Users\a\doc.txt:Zone.Identifier`, `C:\`, "Users/a/doc.txt:Zone.Identifier"},
		{`\\?\C:\mnt\vol\x`, `C:\mnt\vol\`, "x"},
		{`\\?\c:\USERS\a`, `C:\`, "USERS/a"},
		{`\\?\C:\`, `C:\`, ""},
		{`D:\x\y`, `D:\`, "x/y"},
	}
	for _, c := range cases {
		if got := NSPath(c.final, c.mp); got != c.want {
			t.Errorf("%s: got %q want %q", c.final, got, c.want)
		}
	}
}

func TestParseUNC(t *testing.T) {
	h, s, r, ok := ParseUNC(`\\?\UNC\fileserver\share\dir\a.txt`)
	if !ok || h != "fileserver" || s != "share" || r != `dir\a.txt` {
		t.Error(h, s, r, ok)
	}
	if h, s, r, ok = ParseUNC(`\\host\share`); !ok || h != "host" || s != "share" || r != "" {
		t.Error(h, s, r, ok)
	}
	if _, _, _, ok = ParseUNC(`\\?\C:\x`); ok {
		t.Error("drive path taken as UNC")
	}
}

func render(r *probe.Result) string { return r.Elements.Render(grammar.Canonical, registry.Rules{}) }

func TestBuildGPTNTFS(t *testing.T) {
	res := &probe.Result{}
	Build(res, VolumeInfo{
		FinalPath: `\\?\C:\Users\a\doc.txt`, MountPoint: `C:\`, FSName: "NTFS",
		Disk: &DiskInfo{BusType: 0x11, Product: "Samsung SSD 980 ", Serial: "S64DNX0T123456", PartitionStyle: 1,
			HasPartition: true, PartitionNumber: 3, Extents: 1,
			// 5e2a9a6c-1f08-4b7d-8c41-0d52aa77f19b in Windows GUID memory layout
			GPTID: [16]byte{0x6c, 0x9a, 0x2a, 0x5e, 0x08, 0x1f, 0x7d, 0x4b, 0x8c, 0x41, 0x0d, 0x52, 0xaa, 0x77, 0xf1, 0x9b}},
	})
	want := "dev+nvme:/?hint.model=Samsung%20SSD%20980&hint.serial=S64DNX0T123456" +
		"#dev+gpt:/?id.guid=5e2a9a6c-1f08-4b7d-8c41-0d52aa77f19b&id.index=3" +
		"#ns+ntfs:/Users/a/doc.txt"
	if got := render(res); got != want || res.Partial {
		t.Errorf("got %s partial=%v", got, res.Partial)
	}
}

func TestBuildMBRAndFAT(t *testing.T) {
	res := &probe.Result{}
	Build(res, VolumeInfo{FinalPath: `\\?\E:\a.txt`, MountPoint: `E:\`, FSName: "FAT32",
		Disk: &DiskInfo{BusType: 7, PartitionStyle: 0, HasPartition: true, PartitionNumber: 1, MBRSignature: 0x0a1b2c3d, Extents: 1}})
	want := "dev+usb:/#dev+mbr:/?hint.signature=0a1b2c3d&id.index=1#ns+vfat:/a.txt"
	if got := render(res); got != want {
		t.Errorf("got %s", got)
	}
	res = &probe.Result{}
	Build(res, VolumeInfo{FinalPath: `\\?\E:\a.txt`, MountPoint: `E:\`, FSName: "FAT32",
		Disk: &DiskInfo{BusType: 7, Extents: 1}})
	if got := render(res); got != "dev+usb:/#ns+vfat:/a.txt" {
		t.Errorf("whole-disk got %s", got)
	}
}

func TestBuildUNCAndFailures(t *testing.T) {
	res := &probe.Result{}
	Build(res, VolumeInfo{FinalPath: `\\?\UNC\FileServer\share\dir\a.txt`, DriveType: driveRemote})
	if got := render(res); got != "smb://fileserver/share/dir/a.txt" || res.Partial {
		t.Errorf("got %s", got)
	}
	res = &probe.Result{}
	Build(res, VolumeInfo{FinalPath: `\\?\C:\x`, MountPoint: `C:\`, FSName: "NTFS", DiskErr: "access denied"})
	if got := render(res); got != "ns+ntfs:/x" || !res.Partial {
		t.Errorf("got %s partial=%v", got, res.Partial)
	}
	res = &probe.Result{}
	Build(res, VolumeInfo{FinalPath: `\\?\D:\x`, MountPoint: `D:\`, FSName: "CDFS", DriveType: driveCDROM, Label: "BACKUP_2019"})
	if got := render(res); got != "dev+dvdrom:/?hint.volume_id=BACKUP_2019#ns+iso9660:/x" {
		t.Errorf("got %s", got)
	}
	res = &probe.Result{}
	Build(res, VolumeInfo{FinalPath: `\\?\C:\x`, MountPoint: `C:\`, FSName: "NTFS",
		Disk: &DiskInfo{BusType: 0x11, PartitionStyle: 1, HasPartition: true, Extents: 2}})
	if got := render(res); !res.Partial || !strings.HasSuffix(got, "&id.index=0#dev+unknown:/#ns+ntfs:/x") {
		t.Errorf("multi-extent volume must be partial: %s", got)
	}
}

func TestBusDriver(t *testing.T) {
	for bus, want := range map[uint32]string{1: "scsi", 3: "sata", 0xB: "sata", 7: "usb", 0xC: "mmc", 0x11: "nvme", 0xE: "disk"} {
		if got, _ := BusDriver(bus); got != want {
			t.Errorf("bus %x: %s want %s", bus, got, want)
		}
	}
}
