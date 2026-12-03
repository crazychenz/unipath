//go:build windows

package main

import (
	"unipath/internal/probe"
	"unipath/internal/probe/windows"
)

func newProber(o probe.Options) probe.Prober { return windows.New(o) }
