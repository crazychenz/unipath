package mbr

import (
	"errors"
	"testing"

	"unipath/internal/testfix"
)

func TestParse(t *testing.T) {
	b := testfix.MBRSector(0x0a1b2c3d, [][3]uint32{{0x83, 2048, 1000}, {}, {0x07, 4000, 500}})
	tab, err := Parse(b)
	if err != nil || tab.Signature != 0x0a1b2c3d || len(tab.Entries) != 2 || tab.Protective {
		t.Fatalf("%+v %v", tab, err)
	}
	if e := tab.Find(4000); e == nil || e.Index != 3 || e.Type != 0x07 {
		t.Errorf("%+v", e)
	}
	p := testfix.MBRSector(0, [][3]uint32{{0xEE, 1, 99}})
	if tab, _ := Parse(p); !tab.Protective {
		t.Error("protective not detected")
	}
	if _, err := Parse(make([]byte, 512)); !errors.Is(err, ErrNotMBR) {
		t.Error(err)
	}
	if _, err := Parse(make([]byte, 100)); err == nil {
		t.Error("short sector accepted")
	}
}
