// Package testfix generates deterministic on-disk fixtures for tests.
// Nothing here is shipped in the tool, and no sample images are committed.
package testfix

import (
	"encoding/binary"
	"hash/crc32"
	"unicode/utf16"
)

var le = binary.LittleEndian

// Part describes a partition to write.
type Part struct {
	TypeGUID [16]byte
	GUID     [16]byte
	FirstLBA uint64
	LastLBA  uint64
	Name     string
}

// GUID builds an on-disk GUID from its text form's numeric fields.
func GUID(d1 uint32, d2, d3 uint16, d4 [8]byte) [16]byte {
	var g [16]byte
	le.PutUint32(g[0:], d1)
	le.PutUint16(g[4:], d2)
	le.PutUint16(g[6:], d3)
	copy(g[8:], d4[:])
	return g
}

// GPTDisk returns a disk image of totalSectors sectors holding a protective MBR,
// a primary GPT and a backup GPT with numEntries slots of 128 bytes.
func GPTDisk(sector int, totalSectors uint64, diskGUID [16]byte, numEntries int, parts []Part) []byte {
	img := make([]byte, int(totalSectors)*sector)
	// protective MBR
	img[446+4] = 0xEE
	le.PutUint32(img[446+8:], 1)
	le.PutUint32(img[446+12:], uint32(totalSectors-1))
	img[510], img[511] = 0x55, 0xAA

	entries := make([]byte, numEntries*128)
	for i, p := range parts {
		e := entries[i*128:]
		copy(e[0:16], p.TypeGUID[:])
		copy(e[16:32], p.GUID[:])
		le.PutUint64(e[32:], p.FirstLBA)
		le.PutUint64(e[40:], p.LastLBA)
		for j, c := range utf16.Encode([]rune(p.Name)) {
			le.PutUint16(e[56+2*j:], c)
		}
	}
	entSectors := uint64((len(entries) + sector - 1) / sector)
	write := func(hdrLBA, altLBA, entLBA uint64) {
		h := make([]byte, 92)
		copy(h, "EFI PART")
		le.PutUint32(h[8:], 0x00010000)
		le.PutUint32(h[12:], 92)
		le.PutUint64(h[24:], hdrLBA)
		le.PutUint64(h[32:], altLBA)
		le.PutUint64(h[40:], 2+entSectors)
		le.PutUint64(h[48:], totalSectors-2-entSectors)
		copy(h[56:72], diskGUID[:])
		le.PutUint64(h[72:], entLBA)
		le.PutUint32(h[80:], uint32(numEntries))
		le.PutUint32(h[84:], 128)
		le.PutUint32(h[88:], crc32.ChecksumIEEE(entries))
		le.PutUint32(h[16:], crc32.ChecksumIEEE(h))
		copy(img[int(hdrLBA)*sector:], h)
		copy(img[int(entLBA)*sector:], entries)
	}
	write(1, totalSectors-1, 2)
	write(totalSectors-1, 1, totalSectors-1-entSectors)
	return img
}

// MBRSector returns a 512-byte MBR with the given disk signature and entries
// as (type, startLBA, sectors) triples for slots 1..4.
func MBRSector(sig uint32, ents [][3]uint32) []byte {
	b := make([]byte, 512)
	le.PutUint32(b[440:], sig)
	for i, e := range ents {
		o := 446 + 16*i
		b[o+4] = byte(e[0])
		le.PutUint32(b[o+8:], e[1])
		le.PutUint32(b[o+12:], e[2])
	}
	b[510], b[511] = 0x55, 0xAA
	return b
}
