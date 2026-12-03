package main

import (
	"bytes"
	"encoding/json"
	"errors"
	"regexp"
	"strings"
	"testing"

	"unipath/internal/grammar"
	"unipath/internal/probe"
)

type fakeProber struct{ results map[string]*probe.Result }

func (f fakeProber) Probe(p string) (*probe.Result, error) {
	if r, ok := f.results[p]; ok {
		return r, nil
	}
	return nil, errors.New("no such file")
}

func sample(partial bool) *probe.Result {
	nvme := grammar.Element{Type: "dev", Driver: "nvme"}
	nvme.AddFilter("hint.serial", "S1", "sysfs")
	ns := grammar.Element{Type: "ns", Driver: "ext4", Name: "a.txt"}
	dat := grammar.Element{Type: "dat"}
	dat.AddFilter("is.hash", "sha256:::ab", "read")
	r := &probe.Result{Input: "x", RealPath: "/x", Kind: "file", Elements: grammar.Chain{nvme, ns, dat}, Partial: partial}
	r.Warn("something is missing")
	r.Info("fyi")
	return r
}

func runWith(args []string, results map[string]*probe.Result) (int, string, string) {
	var out, errb bytes.Buffer
	code := run(append([]string{"resolve"}, args...), &out, &errb, func(probe.Options) probe.Prober { return fakeProber{results} })
	return code, out.String(), errb.String()
}

func TestTextOutputAndModes(t *testing.T) {
	m := map[string]*probe.Result{"x": sample(false)}
	code, out, errs := runWith([]string{"x"}, m)
	if code != 0 || out != "dev+nvme:/?hint.serial=S1#ns+ext4:/a.txt#dat:/?is.hash=sha256:::ab\n" {
		t.Errorf("%d %q", code, out)
	}
	if !strings.Contains(errs, "warn: something is missing") || strings.Contains(errs, "fyi") {
		t.Errorf("stderr %q", errs)
	}
	_, out, errs = runWith([]string{"--brief", "--verbose", "x"}, m)
	if out != "nvme:?hint.serial=S1#ext4:/a.txt#dat:?is.hash=sha256:ab\n" || !strings.Contains(errs, "fyi") {
		t.Errorf("%q %q", out, errs)
	}
	_, out, _ = runWith([]string{"--lines", "x"}, m)
	if len(strings.Split(strings.TrimSpace(out), "\n")) != 3 {
		t.Errorf("%q", out)
	}
}

func TestExitCodes(t *testing.T) {
	if code, _, errs := runWith([]string{"x"}, map[string]*probe.Result{"x": sample(true)}); code != 2 || !strings.Contains(errs, "partial") {
		t.Errorf("partial: %d %q", code, errs)
	}
	if code, _, _ := runWith([]string{"--strict", "x"}, map[string]*probe.Result{"x": sample(false)}); code != 1 {
		t.Errorf("strict: %d", code)
	}
	if code, _, errs := runWith([]string{"missing"}, nil); code != 1 || !strings.Contains(errs, "missing: no such file") {
		t.Errorf("error: %d %q", code, errs)
	}
	// An error outranks a partial result, in either order.
	m := map[string]*probe.Result{"x": sample(true)}
	if code, _, _ := runWith([]string{"x", "missing"}, m); code != 1 {
		t.Error(code)
	}
	if code, _, _ := runWith([]string{"missing", "x"}, m); code != 1 {
		t.Error(code)
	}
}

func TestUsageAndFlagErrors(t *testing.T) {
	if code, _, errs := runWith(nil, nil); code != 1 || !strings.Contains(errs, "usage: unipath resolve") || strings.Contains(errs, "sysroot") {
		t.Errorf("%d %q", code, errs)
	}
	if code, _, errs := runWith([]string{"--hash", "rot13", "x"}, nil); code != 1 || !strings.Contains(errs, "unknown hash algorithm") {
		t.Errorf("%d %q", code, errs)
	}
	code, out, _ := runWith([]string{"--help"}, nil)
	if code != 0 || !strings.Contains(out, "--brief") || !strings.Contains(out, "-b,") || strings.Contains(out, "sysroot") {
		t.Errorf("help: %d %q", code, out)
	}
}

func top(args ...string) (int, string, string) {
	var out, errb bytes.Buffer
	code := run(args, &out, &errb, func(probe.Options) probe.Prober { return fakeProber{} })
	return code, out.String(), errb.String()
}

func TestSubcommandDispatch(t *testing.T) {
	if code, out, _ := top("--version"); code != 0 || !strings.HasPrefix(out, "unipath ") {
		t.Errorf("%d %q", code, out)
	}
	if code, out, _ := top("-V"); code != 0 || !strings.HasPrefix(out, "unipath ") {
		t.Errorf("%d %q", code, out)
	}
	if code, out, _ := top("--help"); code != 0 || !strings.Contains(out, "resolve") {
		t.Errorf("%d %q", code, out)
	}
	if code, _, errs := top(); code != 1 || !strings.Contains(errs, "commands:") {
		t.Errorf("%d %q", code, errs)
	}
	if code, _, errs := top("bogus"); code != 1 || !strings.Contains(errs, `unknown command "bogus"`) {
		t.Errorf("%d %q", code, errs)
	}
	if code, out, _ := top("help", "resolve"); code != 0 || !strings.Contains(out, "usage: unipath resolve") {
		t.Errorf("%d %q", code, out)
	}
	if code, _, errs := top("help", "bogus"); code != 1 || !strings.Contains(errs, "unknown command") {
		t.Errorf("%d %q", code, errs)
	}
	// The old top-level form (a path as the first argument) is not a command.
	if code, _, _ := top("/etc/hostname"); code != 1 {
		t.Errorf("%d", code)
	}
}

func TestGNUFlagConventions(t *testing.T) {
	m := map[string]*probe.Result{"x": sample(false)}
	_, want, _ := runWith([]string{"--brief", "--lines", "x"}, m)
	// short flags, combined short flags, and flags after the path
	for _, args := range [][]string{{"-b", "-l", "x"}, {"-bl", "x"}, {"x", "--brief", "--lines"}, {"-bl", "--", "x"}} {
		if code, out, errs := runWith(args, m); code != 0 || out != want {
			t.Errorf("%v: %d %q %q", args, code, out, errs)
		}
	}
	// --flag=value and --flag value are equivalent
	if code, _, _ := runWith([]string{"--hash=md5,sha256", "x"}, m); code != 0 {
		t.Errorf("--hash=: %d", code)
	}
	// "--" ends flags, so a path may start with a dash
	if code, _, errs := runWith([]string{"--", "-weird"}, m); code != 1 || !strings.Contains(errs, "-weird: no such file") {
		t.Errorf("-- terminator: %d %q", code, errs)
	}
	// A single dash does not introduce a long word: -brief is -b -r -i ... and is rejected.
	if code, _, errs := runWith([]string{"-brief", "x"}, m); code != 1 || !strings.Contains(errs, "unknown shorthand flag") {
		t.Errorf("-brief: %d %q", code, errs)
	}
}

func TestJSON(t *testing.T) {
	code, out, errs := runWith([]string{"--json", "x", "missing"}, map[string]*probe.Result{"x": sample(false)})
	if code != 1 || errs != "" {
		t.Errorf("%d %q", code, errs)
	}
	var got []jsonResult
	if err := json.Unmarshal([]byte(out), &got); err != nil || len(got) != 2 {
		t.Fatalf("%v %q", err, out)
	}
	if !got[0].Complete || len(got[0].Elements) != 3 || got[0].Elements[0].Filters[0].Source != "sysfs" ||
		got[0].Brief != "nvme:?hint.serial=S1#ext4:/a.txt#dat:?is.hash=sha256:ab" || len(got[0].Diagnostics) != 2 {
		t.Errorf("%+v", got[0])
	}
	if got[1].Error == "" || got[1].Input != "missing" {
		t.Errorf("%+v", got[1])
	}
}

func TestVersionIsSemver(t *testing.T) {
	v := versionString()
	if !regexp.MustCompile(`^\d+\.\d+\.\d+(-[0-9A-Za-z.]+)?(\+[0-9A-Za-z.]+)?$`).MatchString(v) {
		t.Errorf("version %q is not semantic", v)
	}
	if strings.Contains(embeddedVersion, "\n\n") {
		t.Error("VERSION must be one line")
	}
}
