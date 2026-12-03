//go:build !linux && !windows

package main

import (
	"unipath/internal/probe"
	"unipath/internal/probe/stub"
)

func newProber(o probe.Options) probe.Prober { return stub.New(o) }
