// Package mbr parses the four primary entries of a DOS partition table.
package mbr

import (
	"encoding/binary"
	"errors"
	"fmt"
)

var le = binary.LittleEndian

// Entry is one primary partition entry.
type Entry struct {
	Index    int // 1..4
	Type     byte
	StartLBA uint32
	Sectors  uint32
}

// Table is a parsed MBR sector.
type Table struct {
	Signature  uint32
	Entries    []Entry // used entries only
	Protective bool    // contains a 0xEE entry, so a GPT is expected
}

// ErrNotMBR means the 0x55AA boot signature is absent.
var ErrNotMBR = errors.New("no MBR boot signature")

// Parse reads sector 0 (at least 512 bytes).
func Parse(sector []byte) (*Table, error) {
	if len(sector) < 512 {
		return nil, fmt.Errorf("short sector: %d bytes", len(sector))
	}
	if sector[510] != 0x55 || sector[511] != 0xAA {
		return nil, ErrNotMBR
	}
	t := &Table{Signature: le.Uint32(sector[440:444])}
	for i := 0; i < 4; i++ {
		e := sector[446+16*i : 446+16*(i+1)]
		if e[4] == 0 {
			continue
		}
		if e[4] == 0xEE {
			t.Protective = true
		}
		t.Entries = append(t.Entries, Entry{Index: i + 1, Type: e[4], StartLBA: le.Uint32(e[8:12]), Sectors: le.Uint32(e[12:16])})
	}
	return t, nil
}

// Find returns the entry whose start LBA matches, or nil.
func (t *Table) Find(startLBA uint64) *Entry {
	for i := range t.Entries {
		if uint64(t.Entries[i].StartLBA) == startLBA {
			return &t.Entries[i]
		}
	}
	return nil
}
