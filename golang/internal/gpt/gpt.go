// Package gpt parses GUID partition tables. All multi-byte fields are
// little-endian regardless of the host architecture.
package gpt

import (
	"bytes"
	"encoding/binary"
	"errors"
	"fmt"
	"hash/crc32"
	"io"
	"unicode/utf16"
)

var le = binary.LittleEndian

// GUIDString formats a 16-byte on-disk GUID (first three fields little-endian).
func GUIDString(b []byte) string {
	return fmt.Sprintf("%08x-%04x-%04x-%x-%x", le.Uint32(b[0:4]), le.Uint16(b[4:6]), le.Uint16(b[6:8]), b[8:10], b[10:16])
}

// Entry is one used partition entry.
type Entry struct {
	Index     int // 1-based position in the entry array, which Linux uses as the partition number
	TypeGUID  string
	GUID      string
	FirstLBA  uint64
	LastLBA   uint64
	Attribute uint64
	Name      string
}

// Table is a parsed GPT.
type Table struct {
	SectorSize int
	DiskGUID   string
	Entries    []Entry
	UsedBackup bool // the primary header or entries were invalid and the backup was used
}

// Find returns the entry whose first LBA matches (in units of sectorSize), or nil.
func (t *Table) Find(firstLBA uint64) *Entry {
	for i := range t.Entries {
		if t.Entries[i].FirstLBA == firstLBA {
			return &t.Entries[i]
		}
	}
	return nil
}

// ByIndex returns the entry at the 1-based position, or nil.
func (t *Table) ByIndex(n int) *Entry {
	for i := range t.Entries {
		if t.Entries[i].Index == n {
			return &t.Entries[i]
		}
	}
	return nil
}

// ErrNotGPT means the primary header signature is absent.
var ErrNotGPT = errors.New("no GPT signature")

const maxEntriesBytes = 16 << 20

type header struct {
	myLBA, altLBA, entriesLBA uint64
	diskGUID                  string
	numEntries, entrySize     uint32
	entriesCRC                uint32
}

func readHeader(r io.ReaderAt, lba uint64, sector int) (*header, error) {
	buf := make([]byte, sector)
	if _, err := r.ReadAt(buf, int64(lba)*int64(sector)); err != nil {
		return nil, err
	}
	if string(buf[0:8]) != "EFI PART" {
		return nil, ErrNotGPT
	}
	size := le.Uint32(buf[12:16])
	if size < 92 || int(size) > sector {
		return nil, fmt.Errorf("bad header size %d", size)
	}
	want := le.Uint32(buf[16:20])
	tmp := append([]byte(nil), buf[:size]...)
	le.PutUint32(tmp[16:20], 0)
	if crc32.ChecksumIEEE(tmp) != want {
		return nil, errors.New("header CRC mismatch")
	}
	h := &header{
		myLBA: le.Uint64(buf[24:32]), altLBA: le.Uint64(buf[32:40]),
		diskGUID:   GUIDString(buf[56:72]),
		entriesLBA: le.Uint64(buf[72:80]), numEntries: le.Uint32(buf[80:84]),
		entrySize: le.Uint32(buf[84:88]), entriesCRC: le.Uint32(buf[88:92]),
	}
	if h.entrySize < 128 || h.entrySize%8 != 0 {
		return nil, fmt.Errorf("bad entry size %d", h.entrySize)
	}
	if uint64(h.numEntries)*uint64(h.entrySize) > maxEntriesBytes {
		return nil, errors.New("entry array too large")
	}
	return h, nil
}

func readEntries(r io.ReaderAt, h *header, sector int) ([]Entry, error) {
	n := int(h.numEntries) * int(h.entrySize)
	buf := make([]byte, n)
	if _, err := r.ReadAt(buf, int64(h.entriesLBA)*int64(sector)); err != nil {
		return nil, err
	}
	if crc32.ChecksumIEEE(buf) != h.entriesCRC {
		return nil, errors.New("entry array CRC mismatch")
	}
	var out []Entry
	zero := make([]byte, 16)
	for i := 0; i < int(h.numEntries); i++ {
		e := buf[i*int(h.entrySize) : (i+1)*int(h.entrySize)]
		if bytes.Equal(e[0:16], zero) {
			continue
		}
		u16 := make([]uint16, 0, 36)
		for j := 56; j+1 < 128; j += 2 {
			c := le.Uint16(e[j : j+2])
			if c == 0 {
				break
			}
			u16 = append(u16, c)
		}
		out = append(out, Entry{
			Index: i + 1, TypeGUID: GUIDString(e[0:16]), GUID: GUIDString(e[16:32]),
			FirstLBA: le.Uint64(e[32:40]), LastLBA: le.Uint64(e[40:48]), Attribute: le.Uint64(e[48:56]),
			Name: string(utf16.Decode(u16)),
		})
	}
	return out, nil
}

// Parse reads the GPT of a disk with the given logical sector size. diskBytes
// is the disk size, used to locate the backup header when the primary is
// damaged; pass 0 if unknown. ErrNotGPT means the disk has no GPT.
func Parse(r io.ReaderAt, sectorSize int, diskBytes int64) (*Table, error) {
	if sectorSize < 512 || sectorSize&(sectorSize-1) != 0 {
		return nil, fmt.Errorf("bad sector size %d", sectorSize)
	}
	h, perr := readHeader(r, 1, sectorSize)
	if perr == nil {
		if es, err := readEntries(r, h, sectorSize); err == nil {
			return &Table{SectorSize: sectorSize, DiskGUID: h.diskGUID, Entries: es}, nil
		} else {
			perr = err
		}
	}
	if errors.Is(perr, ErrNotGPT) {
		return nil, perr
	}
	// Primary damaged: try the backup header at the last LBA.
	var last uint64
	switch {
	case h != nil:
		last = h.altLBA
	case diskBytes > 0:
		last = uint64(diskBytes/int64(sectorSize)) - 1
	default:
		return nil, perr
	}
	bh, err := readHeader(r, last, sectorSize)
	if err != nil {
		return nil, fmt.Errorf("primary: %v; backup: %v", perr, err)
	}
	es, err := readEntries(r, bh, sectorSize)
	if err != nil {
		return nil, fmt.Errorf("primary: %v; backup: %v", perr, err)
	}
	return &Table{SectorSize: sectorSize, DiskGUID: bh.diskGUID, Entries: es, UsedBackup: true}, nil
}
