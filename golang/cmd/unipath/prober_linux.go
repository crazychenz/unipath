//go:build linux

package main

import (
	"unipath/internal/probe"
	"unipath/internal/probe/linux"
)

func newProber(o probe.Options) probe.Prober { return linux.New(o) }
