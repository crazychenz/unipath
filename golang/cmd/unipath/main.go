// Command unipath works with unipaths, the universal path grammar described in
// the repository README. Each capability is a subcommand; "resolve" translates
// a path on this system into a unipath.
package main

import (
	"os"
)

func main() {
	os.Exit(run(os.Args[1:], os.Stdout, os.Stderr, newProber))
}
