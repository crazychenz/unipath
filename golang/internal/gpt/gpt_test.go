package gpt

import (
	"bytes"
	"errors"
	"testing"

	"unipath/internal/testfix"
)

func fixture(sector int) ([]byte, [16]byte) {
	disk := testfix.GUID(0x11223344, 0x5566, 0x7788, [8]byte{0x99, 0xaa, 0xbb, 0xcc, 0xdd, 0xee, 0xff, 0x00})
	p1 := testfix.GUID(0x5e2a9a6c, 0x1f08, 0x4b7d, [8]byte{0x8c, 0x41, 0x0d, 0x52, 0xaa, 0x77, 0xf1, 0x9b})
	p3 := testfix.GUID(0xdeadbeef, 0x0001, 0x0002, [8]byte{1, 2, 3, 4, 5, 6, 7, 8})
	linuxFS := testfix.GUID(0x0fc63daf, 0x8483, 0x4772, [8]byte{0x8e, 0x79, 0x3d, 0x69, 0xd8, 0x47, 0x7d, 0xe4})
	// Slot 2 is empty, so the third partition keeps index 3.
	img := testfix.GPTDisk(sector, 4096, disk, 128, []testfix.Part{
		{TypeGUID: linuxFS, GUID: p1, FirstLBA: 2048, LastLBA: 3000, Name: "EFI"},
		{},
		{TypeGUID: linuxFS, GUID: p3, FirstLBA: 3001, LastLBA: 4000, Name: "data é"},
	})
	return img, disk
}

func TestParseBothSectorSizes(t *testing.T) {
	for _, sector := range []int{512, 4096} {
		img, _ := fixture(sector)
		tab, err := Parse(bytes.NewReader(img), sector, int64(len(img)))
		if err != nil {
			t.Fatalf("sector %d: %v", sector, err)
		}
		if tab.DiskGUID != "11223344-5566-7788-99aa-bbccddeeff00" {
			t.Error(tab.DiskGUID)
		}
		if len(tab.Entries) != 2 || tab.UsedBackup {
			t.Fatalf("entries %+v backup=%v", tab.Entries, tab.UsedBackup)
		}
		e := tab.ByIndex(1)
		if e == nil || e.GUID != "5e2a9a6c-1f08-4b7d-8c41-0d52aa77f19b" || e.Name != "EFI" || e.FirstLBA != 2048 {
			t.Errorf("%+v", e)
		}
		if e3 := tab.Find(3001); e3 == nil || e3.Index != 3 || e3.Name != "data é" {
			t.Errorf("%+v", e3)
		}
		if tab.ByIndex(2) != nil {
			t.Error("empty slot returned")
		}
	}
}

func TestBackupUsedWhenPrimaryCorrupt(t *testing.T) {
	img, _ := fixture(512)
	img[512+20] ^= 0xff // corrupt primary header CRC area
	tab, err := Parse(bytes.NewReader(img), 512, int64(len(img)))
	if err != nil || !tab.UsedBackup || len(tab.Entries) != 2 {
		t.Fatalf("%+v %v", tab, err)
	}
	// Without a known disk size the backup cannot be found.
	img2, _ := fixture(512)
	img2[512+20] ^= 0xff
	if _, err := Parse(bytes.NewReader(img2), 512, 0); err == nil {
		t.Error("expected failure with unknown disk size")
	}
}

func TestEntriesCRCCorruptBothFail(t *testing.T) {
	img, _ := fixture(512)
	img[2*512+40] ^= 1           // primary entries
	img[len(img)-33*512+40] ^= 1 // backup entries start 33 sectors from the end
	if _, err := Parse(bytes.NewReader(img), 512, int64(len(img))); err == nil || errors.Is(err, ErrNotGPT) {
		t.Errorf("want a CRC failure, got %v", err)
	}
}

func TestNotGPT(t *testing.T) {
	if _, err := Parse(bytes.NewReader(make([]byte, 4096)), 512, 4096); !errors.Is(err, ErrNotGPT) {
		t.Error(err)
	}
}
