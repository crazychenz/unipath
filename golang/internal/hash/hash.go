// Package hash computes the digests carried by is.hash.
package hash

import (
	"crypto/md5"
	"crypto/sha1"
	"crypto/sha256"
	"crypto/sha512"
	"encoding/hex"
	"fmt"
	stdhash "hash"
	"hash/crc32"
	"io"
	"sort"
	"strings"
)

var algos = map[string]func() stdhash.Hash{
	"md5":    md5.New,
	"sha1":   sha1.New,
	"sha256": sha256.New,
	"sha512": sha512.New,
	"crc32":  func() stdhash.Hash { return crc32.NewIEEE() },
}

// Names lists the supported algorithms, sorted.
func Names() []string {
	n := make([]string, 0, len(algos))
	for k := range algos {
		n = append(n, k)
	}
	sort.Strings(n)
	return n
}

// Validate checks and normalizes an algorithm list (lower case, deduplicated, sorted).
func Validate(list []string) ([]string, error) {
	seen := map[string]bool{}
	var out []string
	for _, a := range list {
		a = strings.ToLower(strings.TrimSpace(a))
		if a == "" {
			continue
		}
		if _, ok := algos[a]; !ok {
			return nil, fmt.Errorf("unknown hash algorithm %q (supported: %s)", a, strings.Join(Names(), ", "))
		}
		if !seen[a] {
			seen[a] = true
			out = append(out, a)
		}
	}
	sort.Strings(out)
	return out, nil
}

// Result is a set of digests over one stream.
type Result struct {
	Sums  map[string]string // algorithm -> lower-case hex
	Bytes int64
}

// Compute hashes r in one pass with all requested algorithms.
func Compute(r io.Reader, list []string) (*Result, error) {
	names, err := Validate(list)
	if err != nil {
		return nil, err
	}
	hs := make([]stdhash.Hash, len(names))
	ws := make([]io.Writer, len(names))
	for i, n := range names {
		hs[i] = algos[n]()
		ws[i] = hs[i]
	}
	buf := make([]byte, 1<<20)
	n, err := io.CopyBuffer(io.MultiWriter(ws...), r, buf)
	if err != nil {
		return nil, err
	}
	res := &Result{Sums: map[string]string{}, Bytes: n}
	for i, name := range names {
		res.Sums[name] = hex.EncodeToString(hs[i].Sum(nil))
	}
	return res, nil
}

// Format renders canonical is.hash entries (algo:length:offset:value) for a
// whole stream: length and offset are empty fields.
func Format(sums map[string]string) string {
	names := make([]string, 0, len(sums))
	for n := range sums {
		names = append(names, n)
	}
	sort.Strings(names)
	parts := make([]string, len(names))
	for i, n := range names {
		parts[i] = n + ":::" + sums[n]
	}
	return strings.Join(parts, ",")
}
