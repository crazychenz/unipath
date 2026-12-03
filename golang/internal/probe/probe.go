// Package probe holds the types shared by the platform probers and the
// platform-independent steps that turn file facts into unipath elements.
package probe

import (
	"fmt"
	"io"
	"os"
	"strconv"
	"time"

	"unipath/internal/grammar"
	"unipath/internal/hash"
	"unipath/internal/registry"
)

// Options controls a probe.
type Options struct {
	NoFollow bool
	Hash     []string // validated algorithm names
	NoHash   bool
	MaxBytes int64 // skip hashing files larger than this (0 = no limit)
	SysRoot  string
	MaxDepth int // maximum loop-device recursion
}

// DefaultMaxDepth bounds loop-device backing-file recursion.
const DefaultMaxDepth = 8

// Diag is one diagnostic. Level is "info" or "warn".
type Diag struct {
	Level string `json:"level"`
	Msg   string `json:"msg"`
}

// Result is the outcome for one input path.
type Result struct {
	Input    string
	RealPath string
	Kind     string // file, dir, other
	Elements grammar.Chain
	Diags    []Diag
	// Partial means the chain does not start at a root, so it is not a valid unipath.
	Partial bool
}

func (r *Result) Warn(format string, a ...any) {
	r.Diags = append(r.Diags, Diag{"warn", fmt.Sprintf(format, a...)})
}
func (r *Result) Info(format string, a ...any) {
	r.Diags = append(r.Diags, Diag{"info", fmt.Sprintf(format, a...)})
}

// Prober translates one path.
type Prober interface {
	Probe(path string) (*Result, error)
}

// Facts are the file attributes the tool reports.
type Facts struct {
	Regular  bool
	Dir      bool
	Size     int64
	MTime    time.Time
	Inode    uint64
	HasInode bool
}

// FromFileInfo extracts Facts from a stat result.
func FromFileInfo(fi os.FileInfo) Facts {
	f := Facts{Regular: fi.Mode().IsRegular(), Dir: fi.IsDir(), Size: fi.Size(), MTime: fi.ModTime()}
	f.Inode, f.HasInode = inodeOf(fi)
	return f
}

// Kind names the file type of fi.
func Kind(f Facts) string {
	switch {
	case f.Regular:
		return "file"
	case f.Dir:
		return "dir"
	}
	return "other"
}

// hashFile opens path once, takes its attributes from the open handle, hashes
// it, and returns the digests only if the file did not change underneath us.
func hashFile(path string, algos []string, res *Result) (sums string, size int64, ok bool) {
	f, err := os.Open(path)
	if err != nil {
		res.Warn("cannot open for hashing: %v", err)
		return "", 0, false
	}
	defer f.Close()
	before, err := f.Stat()
	if err != nil {
		res.Warn("cannot stat open file: %v", err)
		return "", 0, false
	}
	if !before.Mode().IsRegular() {
		res.Warn("not a regular file at open time, not hashing")
		return "", 0, false
	}
	hr, err := hash.Compute(io.Reader(f), algos)
	if err != nil {
		res.Warn("read error while hashing: %v", err)
		return "", 0, false
	}
	after, err := f.Stat()
	if err != nil || hr.Bytes != before.Size() || after.Size() != before.Size() || !after.ModTime().Equal(before.ModTime()) {
		res.Warn("file changed while hashing (read %d bytes, size was %d), hash omitted", hr.Bytes, before.Size())
		return "", 0, false
	}
	return hash.Format(hr.Sums), before.Size(), true
}

// Finish adds the file facts to a chain whose last element is the ns element
// naming the target: is.inode and is.mtime on the ns element, and a trailing
// dat element carrying is.hash and is.size for a regular file.
func Finish(res *Result, target string, f Facts, o Options) {
	if len(res.Elements) == 0 {
		return
	}
	ns := &res.Elements[len(res.Elements)-1]
	if f.HasInode {
		ns.AddFilter("is.inode", strconv.FormatUint(f.Inode, 10), "stat")
	}
	if !f.MTime.IsZero() {
		ns.AddFilter("is.mtime", registry.TimeFor(ns.Driver).Encode(f.MTime), "stat")
	}
	if !f.Regular {
		if !f.Dir {
			res.Info("target is not a regular file or directory; no content facts")
		}
		return
	}
	dat := grammar.Element{Type: "dat"}
	skip := ""
	switch {
	case o.NoHash:
		skip = "hashing disabled"
	case o.MaxBytes > 0 && f.Size > o.MaxBytes:
		skip = fmt.Sprintf("file is %d bytes, above --max-bytes", f.Size)
	}
	if skip != "" {
		res.Info("%s: no hash", skip)
		dat.AddFilter("is.size", strconv.FormatInt(f.Size, 10), "stat")
	} else if sums, size, ok := hashFile(target, o.Hash, res); ok {
		dat.AddFilter("is.hash", sums, "read")
		dat.AddFilter("is.size", strconv.FormatInt(size, 10), "stat")
	} else {
		dat.AddFilter("is.size", strconv.FormatInt(f.Size, 10), "stat")
	}
	res.Elements = append(res.Elements, dat)
}
