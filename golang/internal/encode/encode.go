// Package encode implements the percent-encoding rules of the unipath grammar
// (README section 3): unreserved characters are never encoded, hex digits are
// upper case, and each context has its own set of characters that may stay
// literal. A raw '#' is always encoded because '#' is the chain separator, and
// "'" is always encoded so a whole chain can sit inside shell single quotes.
package encode

import (
	"fmt"
	"strings"
)

const upperHex = "0123456789ABCDEF"

// Allow reports whether a byte may appear literally.
type Allow func(c byte) bool

func isUnreserved(c byte) bool {
	switch {
	case c >= 'a' && c <= 'z', c >= 'A' && c <= 'Z', c >= '0' && c <= '9':
		return true
	}
	return c == '-' || c == '.' || c == '_' || c == '~'
}

func setOf(extra string) Allow {
	return func(c byte) bool { return isUnreserved(c) || strings.IndexByte(extra, c) >= 0 }
}

var (
	// Path is used for the name part of an element path. ':' stays literal
	// because NTFS stream syntax (name:stream) lives in the path.
	Path = setOf("/:@!$&()*+,;=")
	// Query is used for query keys and values.
	Query = setOf("/:@,!$()*;")
	// Authority is used for the host[:port] or bucket of a remote element.
	Authority = setOf(":!$&()*+,;=[]")
)

// Encode percent-encodes every byte of s that allow rejects.
func Encode(s string, allow Allow) string {
	var b strings.Builder
	b.Grow(len(s))
	for i := 0; i < len(s); i++ {
		c := s[i]
		if allow(c) {
			b.WriteByte(c)
			continue
		}
		b.WriteByte('%')
		b.WriteByte(upperHex[c>>4])
		b.WriteByte(upperHex[c&15])
	}
	return b.String()
}

func unhex(c byte) (byte, bool) {
	switch {
	case c >= '0' && c <= '9':
		return c - '0', true
	case c >= 'a' && c <= 'f':
		return c - 'a' + 10, true
	case c >= 'A' && c <= 'F':
		return c - 'A' + 10, true
	}
	return 0, false
}

// Decode reverses percent-encoding. A malformed escape is an error.
func Decode(s string) (string, error) {
	if !strings.Contains(s, "%") {
		return s, nil
	}
	var b strings.Builder
	for i := 0; i < len(s); i++ {
		if s[i] != '%' {
			b.WriteByte(s[i])
			continue
		}
		if i+2 >= len(s) {
			return "", fmt.Errorf("truncated escape at %d", i)
		}
		hi, ok1 := unhex(s[i+1])
		lo, ok2 := unhex(s[i+2])
		if !ok1 || !ok2 {
			return "", fmt.Errorf("bad escape at %d", i)
		}
		b.WriteByte(hi<<4 | lo)
		i += 2
	}
	return b.String(), nil
}
