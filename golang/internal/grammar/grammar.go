// Package grammar models unipath elements and renders them in canonical and
// brief form (README sections 3 and 4). It only renders: the tool produces
// unipaths and does not parse arbitrary ones.
package grammar

import (
	"sort"
	"strings"

	"unipath/internal/encode"
)

// Mode selects the rendering form.
type Mode int

const (
	Canonical Mode = iota
	Brief
)

// Reserved annotation prefixes (a closed set, README section 3).
var reservedPrefixes = []string{"id.", "is.", "hint.", "cred."}

// KV is one query key. Src records which source supplied the fact (for JSON
// provenance); it is never rendered.
type KV struct {
	Key      string
	Value    string
	HasValue bool // native keys only: false renders a bare key
	Src      string
}

// Element is one encapsulation: a driver, a locator and annotations.
type Element struct {
	Type       string // "dev", "dat", "ns"
	Driver     string // empty for the bare dat pass-through; the scheme for native elements
	Native     bool   // a native scheme is written under its own name, with no type+
	Authority  string
	Name       string // decoded path after the first '/', as raw bytes
	NativeKeys []KV   // native query keys, original order
	Filters    []KV   // annotation keys (id. is. hint. cred.)
}

// Rules supplies registry knowledge to brief form.
type Rules interface {
	// SingleOutput reports whether the driver has a single output type, so
	// "type+" may be dropped.
	SingleOutput(typ, driver string) bool
	// Default returns a filter's static default for the driver.
	Default(typ, driver, key string) (string, bool)
}

// AddFilter appends an annotation filter.
func (e *Element) AddFilter(key, value, src string) {
	e.Filters = append(e.Filters, KV{Key: key, Value: value, HasValue: true, Src: src})
}

// Filter returns the value of an annotation filter.
func (e *Element) Filter(key string) (string, bool) {
	for _, f := range e.Filters {
		if f.Key == key {
			return f.Value, true
		}
	}
	return "", false
}

// Scheme renders the scheme part for the given mode.
func (e *Element) Scheme(mode Mode, r Rules) string {
	switch {
	case e.Native:
		return e.Driver
	case e.Driver == "":
		return e.Type
	case mode == Brief && r != nil && r.SingleOutput(e.Type, e.Driver):
		return e.Driver
	}
	return e.Type + "+" + e.Driver
}

func isReserved(key string) bool {
	for _, p := range reservedPrefixes {
		if strings.HasPrefix(key, p) {
			return true
		}
	}
	return false
}

// escapeNativeKey adds the extra leading '~' a native key needs when it starts
// with a reserved prefix or with '~'.
func escapeNativeKey(k string) string {
	if isReserved(k) || strings.HasPrefix(k, "~") {
		return "~" + k
	}
	return k
}

// briefHash turns canonical is.hash entries (algo:length:offset:value) into
// algo:value where length and offset are the defaults and the digest has no colon.
func briefHash(v string) string {
	parts := strings.Split(v, ",")
	for i, p := range parts {
		f := strings.Split(p, ":")
		if len(f) == 4 && f[1] == "" && f[2] == "" && f[3] != "" {
			parts[i] = f[0] + ":" + f[3]
		}
	}
	return strings.Join(parts, ",")
}

// Render renders one element.
func (e *Element) Render(mode Mode, r Rules) string {
	var b strings.Builder
	b.WriteString(e.Scheme(mode, r))
	b.WriteByte(':')
	if e.Authority != "" {
		b.WriteString("//")
		b.WriteString(encode.Encode(e.Authority, encode.Authority))
	}
	if e.Name != "" || e.Authority != "" || mode == Canonical {
		b.WriteByte('/')
	}
	b.WriteString(encode.Encode(e.Name, encode.Path))

	var q []string
	for _, kv := range e.NativeKeys {
		s := encode.Encode(escapeNativeKey(kv.Key), encode.Query)
		if kv.HasValue {
			s += "=" + encode.Encode(kv.Value, encode.Query)
		}
		q = append(q, s)
	}
	fs := append([]KV(nil), e.Filters...)
	sort.SliceStable(fs, func(i, j int) bool {
		if fs[i].Key != fs[j].Key {
			return fs[i].Key < fs[j].Key
		}
		return fs[i].Value < fs[j].Value
	})
	for _, f := range fs {
		v := f.Value
		if mode == Brief {
			if r != nil {
				if d, ok := r.Default(e.Type, e.Driver, f.Key); ok && d == v {
					continue
				}
			}
			if f.Key == "is.hash" {
				v = briefHash(v)
			}
		}
		q = append(q, encode.Encode(f.Key, encode.Query)+"="+encode.Encode(v, encode.Query))
	}
	if len(q) > 0 {
		b.WriteByte('?')
		b.WriteString(strings.Join(q, "&"))
	}
	return b.String()
}

// Chain is an ordered list of elements, root first.
type Chain []Element

// Render joins the elements with '#'.
func (c Chain) Render(mode Mode, r Rules) string {
	parts := make([]string, len(c))
	for i := range c {
		parts[i] = c[i].Render(mode, r)
	}
	return strings.Join(parts, "#")
}
