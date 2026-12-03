package hash

import (
	"bytes"
	"strings"
	"testing"
)

func TestKnownDigests(t *testing.T) {
	r, err := Compute(strings.NewReader("abc"), []string{"sha256", "md5", "crc32", "sha1"})
	if err != nil {
		t.Fatal(err)
	}
	want := map[string]string{
		"md5":    "900150983cd24fb0d6963f7d28e17f72",
		"sha1":   "a9993e364706816aba3e25717850c26c9cd0d89d",
		"sha256": "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad",
		"crc32":  "352441c2",
	}
	for k, v := range want {
		if r.Sums[k] != v {
			t.Errorf("%s = %s want %s", k, r.Sums[k], v)
		}
	}
	if r.Bytes != 3 {
		t.Error(r.Bytes)
	}
	if got := Format(map[string]string{"sha256": "bb", "md5": "aa"}); got != "md5:::aa,sha256:::bb" {
		t.Error(got)
	}
}

func TestEmptyAndLarge(t *testing.T) {
	r, err := Compute(strings.NewReader(""), []string{"sha256"})
	if err != nil || r.Sums["sha256"] != "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855" || r.Bytes != 0 {
		t.Error(r, err)
	}
	big := bytes.Repeat([]byte{0x61}, 3<<20+17) // larger than the buffer
	r, err = Compute(bytes.NewReader(big), []string{"crc32", "md5"})
	if err != nil || r.Bytes != int64(len(big)) {
		t.Error(r, err)
	}
}

func TestValidate(t *testing.T) {
	got, err := Validate([]string{"SHA256", "md5", "sha256", " "})
	if err != nil || strings.Join(got, ",") != "md5,sha256" {
		t.Error(got, err)
	}
	if _, err := Validate([]string{"rot13"}); err == nil {
		t.Error("unknown accepted")
	}
}
