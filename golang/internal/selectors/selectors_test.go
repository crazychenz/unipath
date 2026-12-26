package selectors

import (
	"encoding/json"
	"os"
	"reflect"
	"testing"

	"unipath/internal/grammar"
	"unipath/internal/registry"
)

// testdata/selectors.json is shared with the Python and Rust tests. Set UNIPATH_WRITE_CORPUS=1
// to regenerate its canonical and brief strings from this renderer.

type row struct {
	Type       string      `json:"type"`
	Driver     string      `json:"driver"`
	Native     bool        `json:"native"`
	Authority  string      `json:"authority"`
	Name       string      `json:"name"`
	NativeKeys [][]*string `json:"native_keys"`
	Filters    [][]string  `json:"filters"`
	Valid      bool        `json:"valid"`
	Refs       [][]string  `json:"refs"`
	Canonical  string      `json:"canonical"`
	Brief      string      `json:"brief"`
}

func (r row) element() grammar.Element {
	e := grammar.Element{Type: r.Type, Driver: r.Driver, Native: r.Native, Authority: r.Authority, Name: r.Name}
	for _, kv := range r.NativeKeys {
		k := grammar.KV{Key: *kv[0]}
		if kv[1] != nil {
			k.Value, k.HasValue = *kv[1], true
		}
		e.NativeKeys = append(e.NativeKeys, k)
	}
	for _, f := range r.Filters {
		e.AddFilter(f[0], f[1], "")
	}
	return e
}

func TestSharedSelectorCorpus(t *testing.T) {
	path := "../../../testdata/selectors.json"
	data, err := os.ReadFile(path)
	if err != nil {
		t.Fatal(err)
	}
	var rows []row
	if err := json.Unmarshal(data, &rows); err != nil {
		t.Fatal(err)
	}
	write := os.Getenv("UNIPATH_WRITE_CORPUS") != ""
	for i := range rows {
		e := rows[i].element()
		canon, brief := e.Render(grammar.Canonical, registry.Rules{}), e.Render(grammar.Brief, registry.Rules{})
		if write {
			rows[i].Canonical, rows[i].Brief = canon, brief
			continue
		}
		if canon != rows[i].Canonical || brief != rows[i].Brief {
			t.Errorf("row %d render:\n %s\n %s\nwant\n %s\n %s", i, canon, brief, rows[i].Canonical, rows[i].Brief)
		}
		if got := Check(e) == ""; got != rows[i].Valid {
			t.Errorf("row %d (%s): valid=%v want %v (%s)", i, canon, got, rows[i].Valid, Check(e))
		}
		var refs [][]string
		for _, r := range References(e) {
			refs = append(refs, []string{r.Key, r.Kind, r.Value})
		}
		if !reflect.DeepEqual(refs, rows[i].Refs) && !(len(refs) == 0 && len(rows[i].Refs) == 0) {
			t.Errorf("row %d refs %v want %v", i, refs, rows[i].Refs)
		}
	}
	if write {
		out := "[\n"
		for i, r := range rows {
			b, _ := json.Marshal(r)
			out += string(b)
			if i < len(rows)-1 {
				out += ","
			}
			out += "\n"
		}
		if err := os.WriteFile(path, []byte(out+"]\n"), 0o644); err != nil {
			t.Fatal(err)
		}
	}
}
