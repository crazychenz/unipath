// Package selectors implements the selector rules of the pparse additions (PPARSE-DRAFT.md):
// dat+slice, ns+pparse and references in id.* values. Entity identity (UUIDs) is not here.
package selectors

import (
	"regexp"
	"strconv"

	"unipath/internal/grammar"
	"unipath/internal/registry"
)

var (
	decimal = regexp.MustCompile(`^(0|[1-9][0-9]*)$`)
	digest  = regexp.MustCompile(`^[0-9a-f]{64}$`)
	scheme  = regexp.MustCompile(`^[A-Za-z][A-Za-z0-9+.\-]*:`)
)

func isDecimal(s string) bool {
	if !decimal.MatchString(s) {
		return false
	}
	_, err := strconv.ParseUint(s, 10, 64)
	return err == nil
}

func filterValues(e grammar.Element, key string) []string {
	var out []string
	for _, f := range e.Filters {
		if f.Key == key {
			out = append(out, f.Value)
		}
	}
	return out
}

// Check returns the first selector rule the element breaks, or "" when it is fine. Only
// dat+slice and ns+pparse have rules.
func Check(e grammar.Element) string {
	if e.Native {
		return ""
	}
	switch {
	case e.Type == "dat" && e.Driver == "slice":
		if e.Name != "" {
			return "dat+slice has the path '/'"
		}
		seen := map[string]int{}
		for _, k := range e.NativeKeys {
			seen[k.Key]++
		}
		if len(e.NativeKeys) != 2 || seen["offset"] != 1 || seen["length"] != 1 {
			return "dat+slice takes exactly the keys offset and length"
		}
		for _, k := range e.NativeKeys {
			if !k.HasValue || !isDecimal(k.Value) {
				return k.Key + " must be a non-negative decimal integer"
			}
		}
	case e.Type == "ns" && e.Driver == "pparse":
		if len(e.NativeKeys) > 0 {
			return "ns+pparse has no native keys"
		}
		if e.Name != "" {
			for _, part := range splitSlash(e.Name) {
				if !isDecimal(part) {
					return "the ns+pparse path is a list of decimal child indexes"
				}
			}
		}
		for _, key := range []string{"id.parser", "id.pversion"} {
			v := filterValues(e, key)
			if len(v) != 1 {
				return key + " must appear exactly once"
			}
			if v[0] == "" {
				return key + " must not be empty"
			}
		}
		fixed := filterValues(e, "id.fixed")
		if len(fixed) > 1 || (len(fixed) == 1 && !digest.MatchString(fixed[0])) {
			return "id.fixed is one lower-case SHA-256 hex digest"
		}
	}
	return ""
}

func splitSlash(s string) []string {
	var out []string
	start := 0
	for i := 0; i <= len(s); i++ {
		if i == len(s) || s[i] == '/' {
			out = append(out, s[start:i])
			start = i + 1
		}
	}
	return out
}

// Ref is an id.* value that names another entity.
type Ref struct {
	Key   string
	Kind  string // "absolute": a complete unipath; "relative": a path with no scheme
	Value string
}

// References lists the id.* values the registry declares as references for the element's driver.
func References(e grammar.Element) []Ref {
	d, ok := registry.Lookup(e.Type, e.Driver)
	if !ok || len(d.References) == 0 {
		return nil
	}
	var out []Ref
	for _, f := range e.Filters {
		for _, k := range d.References {
			if f.Key != k {
				continue
			}
			kind := "relative"
			if scheme.MatchString(f.Value) {
				kind = "absolute"
			}
			out = append(out, Ref{f.Key, kind, f.Value})
		}
	}
	return out
}
