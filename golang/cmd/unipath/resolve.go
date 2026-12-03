package main

import (
	"encoding/json"
	"fmt"
	"io"
	"strings"

	"github.com/spf13/pflag"

	"unipath/internal/grammar"
	"unipath/internal/hash"
	"unipath/internal/probe"
	"unipath/internal/registry"
)

const resolveUsage = `usage: unipath resolve [flags] path...

Translate each path into a unipath (best effort) and print it, one per line.
Facts that cannot be established are omitted, never guessed, and reported on stderr.

flags:
`

const exitNote = `
exit status: 0 every chain complete; 2 some chain is partial (it does not start
at a root, so it is not a valid unipath); 1 usage error, unreadable path, or
a warning under --strict.
`

type jsonFilter struct {
	Key    string `json:"key"`
	Value  string `json:"value"`
	Source string `json:"source,omitempty"`
}

type jsonElement struct {
	Scheme    string       `json:"scheme"`
	Canonical string       `json:"canonical"`
	Brief     string       `json:"brief"`
	Filters   []jsonFilter `json:"filters,omitempty"`
}

type jsonResult struct {
	Input       string        `json:"input"`
	RealPath    string        `json:"real_path,omitempty"`
	Kind        string        `json:"kind,omitempty"`
	Complete    bool          `json:"complete"`
	Canonical   string        `json:"canonical,omitempty"`
	Brief       string        `json:"brief,omitempty"`
	Elements    []jsonElement `json:"elements,omitempty"`
	Diagnostics []probe.Diag  `json:"diagnostics,omitempty"`
	Error       string        `json:"error,omitempty"`
}

func toJSON(r *probe.Result) jsonResult {
	rules := registry.Rules{}
	j := jsonResult{
		Input: r.Input, RealPath: r.RealPath, Kind: r.Kind, Complete: !r.Partial,
		Canonical: r.Elements.Render(grammar.Canonical, rules), Brief: r.Elements.Render(grammar.Brief, rules),
		Diagnostics: r.Diags,
	}
	for i := range r.Elements {
		e := &r.Elements[i]
		je := jsonElement{Scheme: e.Scheme(grammar.Canonical, rules),
			Canonical: e.Render(grammar.Canonical, rules), Brief: e.Render(grammar.Brief, rules)}
		for _, f := range e.Filters {
			je.Filters = append(je.Filters, jsonFilter{f.Key, f.Value, f.Src})
		}
		j.Elements = append(j.Elements, je)
	}
	return j
}

func runResolve(args []string, stdout, stderr io.Writer, mk func(probe.Options) probe.Prober) int {
	fl := pflag.NewFlagSet("unipath resolve", pflag.ContinueOnError)
	fl.SetOutput(stderr)
	fl.SortFlags = false
	var (
		brief    = fl.BoolP("brief", "b", false, "print brief form instead of canonical form")
		asJSON   = fl.BoolP("json", "j", false, "print a JSON array with one result per path")
		lines    = fl.BoolP("lines", "l", false, "print one element per line")
		algos    = fl.String("hash", "sha256", "comma-separated hash algorithms ("+strings.Join(hash.Names(), ", ")+")")
		noHash   = fl.BoolP("no-hash", "n", false, "do not hash file contents")
		maxBytes = fl.Int64("max-bytes", 0, "skip hashing files larger than this many bytes (0 = no limit)")
		noFollow = fl.BoolP("no-follow", "P", false, "do not resolve a final symlink; name the link itself")
		strict   = fl.BoolP("strict", "s", false, "treat any warning as an error (exit status 1)")
		verbose  = fl.BoolP("verbose", "v", false, "also print informational diagnostics")
		sysroot  = fl.String("sysroot", "", "")
	)
	fl.MarkHidden("sysroot")
	usage := func(w io.Writer) {
		fmt.Fprint(w, resolveUsage)
		fmt.Fprint(w, fl.FlagUsages())
		fmt.Fprint(w, exitNote)
	}
	if err := fl.Parse(args); err != nil {
		if err == pflag.ErrHelp {
			usage(stdout) // help that was asked for goes to stdout
			return 0
		}
		fmt.Fprintln(stderr, "unipath resolve:", err)
		fmt.Fprintln(stderr, "Run 'unipath resolve --help' for usage.")
		return 1
	}
	if fl.NArg() == 0 {
		usage(stderr)
		return 1
	}
	names, err := hash.Validate(strings.Split(*algos, ","))
	if err != nil || (len(names) == 0 && !*noHash) {
		if err == nil {
			err = fmt.Errorf("no hash algorithm given")
		}
		fmt.Fprintln(stderr, "unipath resolve:", err)
		return 1
	}
	prober := mk(probe.Options{NoFollow: *noFollow, Hash: names, NoHash: *noHash, MaxBytes: *maxBytes, SysRoot: *sysroot})

	mode := grammar.Canonical
	if *brief {
		mode = grammar.Brief
	}
	var jsonOut []jsonResult
	status := 0
	bump := func(code int) {
		// 1 (error) outranks 2 (partial).
		if code == 1 || (code == 2 && status == 0) {
			status = code
		}
	}
	for _, p := range fl.Args() {
		res, err := prober.Probe(p)
		if err != nil {
			bump(1)
			if *asJSON {
				jsonOut = append(jsonOut, jsonResult{Input: p, Error: err.Error()})
			} else {
				fmt.Fprintf(stderr, "unipath: %s: %v\n", p, err)
			}
			continue
		}
		if res.Partial {
			bump(2)
		}
		for _, d := range res.Diags {
			if d.Level == "warn" && *strict {
				bump(1)
			}
		}
		if *asJSON {
			jsonOut = append(jsonOut, toJSON(res))
			continue
		}
		for _, d := range res.Diags {
			if d.Level == "warn" || *verbose {
				fmt.Fprintf(stderr, "unipath: %s: %s: %s\n", p, d.Level, d.Msg)
			}
		}
		if res.Partial {
			fmt.Fprintf(stderr, "unipath: %s: partial: the chain below does not start at a root\n", p)
		}
		if *lines {
			for i := range res.Elements {
				fmt.Fprintln(stdout, res.Elements[i].Render(mode, registry.Rules{}))
			}
		} else {
			fmt.Fprintln(stdout, res.Elements.Render(mode, registry.Rules{}))
		}
	}
	if *asJSON {
		if jsonOut == nil {
			jsonOut = []jsonResult{}
		}
		enc := json.NewEncoder(stdout)
		enc.SetIndent("", "  ")
		enc.SetEscapeHTML(false)
		if err := enc.Encode(jsonOut); err != nil {
			fmt.Fprintln(stderr, "unipath:", err)
			return 1
		}
	}
	return status
}
