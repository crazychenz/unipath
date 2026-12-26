package probe

import (
	"os"
	"path/filepath"
	"strings"
	"testing"

	"unipath/internal/grammar"
	"unipath/internal/registry"
)

func finish(t *testing.T, path string, o Options) *Result {
	t.Helper()
	fi, err := os.Stat(path)
	if err != nil {
		t.Fatal(err)
	}
	res := &Result{Elements: grammar.Chain{{Type: "ns", Driver: "ext4", Name: "x"}}}
	Finish(res, path, FromFileInfo(fi), o)
	return res
}

func render(r *Result) string { return r.Elements.Render(grammar.Canonical, registry.Rules{}) }

func TestFinishHashesRegularFile(t *testing.T) {
	p := filepath.Join(t.TempDir(), "f")
	os.WriteFile(p, []byte("hello"), 0o644)
	got := render(finish(t, p, Options{Hash: []string{"sha256", "md5"}}))
	if !strings.Contains(got, "#dat:/?is.hash=md5:::5d41402abc4b2a76b9719d911017c592,sha256:::2cf24dba5fb0a30e26e83b2ac5b9e29e1b161e5c1fa7425e73043362938b9824&is.size=5") {
		t.Error(got)
	}
	if !strings.Contains(got, "is.mtime=") {
		t.Error("no mtime:", got)
	}
}

func TestFinishZeroByteAndDirectory(t *testing.T) {
	dir := t.TempDir()
	p := filepath.Join(dir, "empty")
	os.WriteFile(p, nil, 0o644)
	got := render(finish(t, p, Options{Hash: []string{"sha256"}}))
	if !strings.Contains(got, "is.hash=sha256:::e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855&is.size=0") {
		t.Error(got)
	}
	if got := render(finish(t, dir, Options{Hash: []string{"sha256"}})); strings.Contains(got, "#dat:") {
		t.Error("directory got a dat element:", got)
	}
}

func TestFinishFileReplacedBeforeHashing(t *testing.T) {
	dir := t.TempDir()
	p, other := filepath.Join(dir, "f"), filepath.Join(dir, "g")
	os.WriteFile(p, []byte("hello"), 0o644)
	os.WriteFile(other, []byte("other"), 0o644)
	fi, err := os.Stat(p)
	if err != nil {
		t.Fatal(err)
	}
	if err := os.Rename(other, p); err != nil {
		t.Fatal(err)
	}
	res := &Result{Elements: grammar.Chain{{Type: "ns", Driver: "ext4", Name: "x"}}}
	Finish(res, p, FromFileInfo(fi), Options{Hash: []string{"sha256"}})
	if got := render(res); !strings.HasSuffix(got, "#dat:/?is.size=5") || len(res.Diags) != 1 {
		t.Errorf("%s %v", got, res.Diags)
	}
}

func TestFinishUnreadableKeepsSize(t *testing.T) {
	if os.Geteuid() == 0 {
		t.Skip("root can read anything")
	}
	p := filepath.Join(t.TempDir(), "secret")
	os.WriteFile(p, []byte("hello"), 0o000)
	res := finish(t, p, Options{Hash: []string{"sha256"}})
	if got := render(res); !strings.HasSuffix(got, "#dat:/?is.size=5") {
		t.Error(got)
	}
	if len(res.Diags) == 0 || !strings.Contains(res.Diags[0].Msg, "cannot open") {
		t.Errorf("%+v", res.Diags)
	}
}

func TestFinishDetectsSizeMismatch(t *testing.T) {
	// /proc files report size 0 but yield data, like a file that grew while we read it.
	const p = "/proc/self/status"
	if _, err := os.Stat(p); err != nil {
		t.Skip("no /proc")
	}
	res := finish(t, p, Options{Hash: []string{"sha256"}})
	if got := render(res); strings.Contains(got, "is.hash") {
		t.Errorf("torn read was hashed: %s", got)
	}
	found := false
	for _, d := range res.Diags {
		found = found || strings.Contains(d.Msg, "changed while hashing")
	}
	if !found {
		t.Errorf("%+v", res.Diags)
	}
}
