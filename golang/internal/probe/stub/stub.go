// Package stub is the prober for platforms with no implementation yet.
package stub

import (
	"fmt"
	"runtime"

	"unipath/internal/probe"
)

// Prober always reports that the platform is unsupported.
type Prober struct{}

// New returns the stub prober.
func New(probe.Options) *Prober { return &Prober{} }

// Probe implements probe.Prober.
func (*Prober) Probe(string) (*probe.Result, error) {
	return nil, fmt.Errorf("unsupported platform %s/%s: unipath can probe linux and windows only", runtime.GOOS, runtime.GOARCH)
}
