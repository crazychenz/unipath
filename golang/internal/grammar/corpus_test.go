package grammar

import (
	"encoding/json"
	"os"
	"testing"

	"unipath/internal/registry"
)

// The shared parity corpus (testdata/corpus.json) is also read by the Rust crate's tests.
// Set UNIPATH_WRITE_CORPUS=1 to regenerate the expected strings from this renderer.

type corpusRow struct {
	Type       string      `json:"type"`
	Driver     string      `json:"driver"`
	Native     bool        `json:"native"`
	Authority  string      `json:"authority"`
	Name       string      `json:"name"`
	NativeKeys [][]*string `json:"native_keys"`
	Filters    [][]string  `json:"filters"`
	Canonical  string      `json:"canonical"`
	Brief      string      `json:"brief"`
}

func (r corpusRow) element() Element {
	e := Element{Type: r.Type, Driver: r.Driver, Native: r.Native, Authority: r.Authority, Name: r.Name}
	for _, kv := range r.NativeKeys {
		k := KV{Key: *kv[0]}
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

func TestSharedCorpus(t *testing.T) {
	path := "../../../testdata/corpus.json"
	data, err := os.ReadFile(path)
	if err != nil {
		t.Fatal(err)
	}
	var rows []corpusRow
	if err := json.Unmarshal(data, &rows); err != nil {
		t.Fatal(err)
	}
	write := os.Getenv("UNIPATH_WRITE_CORPUS") != ""
	for i := range rows {
		e := rows[i].element()
		canon, brief := e.Render(Canonical, registry.Rules{}), e.Render(Brief, registry.Rules{})
		if write {
			rows[i].Canonical, rows[i].Brief = canon, brief
			continue
		}
		if canon != rows[i].Canonical || brief != rows[i].Brief {
			t.Errorf("row %d:\n canonical %s\n      want %s\n brief %s\n  want %s", i, canon, rows[i].Canonical, brief, rows[i].Brief)
		}
	}
	if write {
		// One object per line keeps diffs readable.
		out := "[\n"
		for i, r := range rows {
			b, _ := json.Marshal(r)
			out += string(b)
			if i < len(rows)-1 {
				out += ","
			}
			out += "\n"
		}
		out += "]\n"
		if err := os.WriteFile(path, []byte(out), 0o644); err != nil {
			t.Fatal(err)
		}
	}
}
