package main

import (
	_ "embed"
	"fmt"
	"io"
	"sort"
	"strings"

	"unipath/internal/probe"
)

// embeddedVersion is the release version, the single source of truth (cmd/unipath/VERSION).
//
//go:embed VERSION
var embeddedVersion string

// version, when non-empty, overrides the embedded version. scripts/build.sh sets it with
// -ldflags "-X main.version=..." to mark builds that are not an exact release (0.1.0+abc1234).
var version string

func versionString() string {
	if version != "" {
		return version
	}
	return strings.TrimSpace(embeddedVersion)
}

// deps are the things a subcommand may need from the platform; tests replace them.
type deps struct {
	newProber func(probe.Options) probe.Prober
}

type command struct {
	name    string
	summary string
	run     func(args []string, stdout, stderr io.Writer, d deps) int
}

// commands is the subcommand table. A new subcommand is one more entry.
var commands = []command{
	{"resolve", "translate paths on this system into unipaths", func(args []string, stdout, stderr io.Writer, d deps) int {
		return runResolve(args, stdout, stderr, d.newProber)
	}},
}

func findCommand(name string) *command {
	for i := range commands {
		if commands[i].name == name {
			return &commands[i]
		}
	}
	return nil
}

func topUsage(w io.Writer) {
	fmt.Fprint(w, "usage: unipath <command> [flags] [args]\n\ncommands:\n")
	names := make([]string, 0, len(commands))
	for _, c := range commands {
		names = append(names, c.name)
	}
	sort.Strings(names)
	for _, n := range names {
		fmt.Fprintf(w, "  %-10s %s\n", n, findCommand(n).summary)
	}
	fmt.Fprint(w, "  help       show help for a command (unipath help resolve)\n")
	fmt.Fprint(w, "\nflags:\n  -V, --version   print the version and exit\n  -h, --help      show this help\n")
	fmt.Fprint(w, "\nRun 'unipath <command> --help' for the flags of a command.\n")
}

func run(args []string, stdout, stderr io.Writer, mk func(probe.Options) probe.Prober) int {
	d := deps{newProber: mk}
	if len(args) == 0 {
		topUsage(stderr)
		return 1
	}
	switch args[0] {
	case "-h", "--help":
		topUsage(stdout)
		return 0
	case "-V", "--version":
		fmt.Fprintln(stdout, "unipath", versionString())
		return 0
	case "help":
		if len(args) == 1 {
			topUsage(stdout)
			return 0
		}
		c := findCommand(args[1])
		if c == nil {
			fmt.Fprintf(stderr, "unipath: unknown command %q\n", args[1])
			topUsage(stderr)
			return 1
		}
		return c.run([]string{"--help"}, stdout, stderr, d)
	}
	c := findCommand(args[0])
	if c == nil {
		fmt.Fprintf(stderr, "unipath: unknown command %q\n\n", args[0])
		topUsage(stderr)
		return 1
	}
	return c.run(args[1:], stdout, stderr, d)
}
