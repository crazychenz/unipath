package linux

import (
	"fmt"
	"os"
	"path"
	"path/filepath"
	"strings"

	"unipath/internal/grammar"
	"unipath/internal/probe"
	"unipath/internal/registry"
)

// Prober translates paths on a Linux system.
type Prober struct {
	opts probe.Options
	env  Env
}

// NewWithEnv builds a prober over an explicit environment (used by tests).
func NewWithEnv(o probe.Options, e Env) *Prober { return &Prober{opts: o, env: e} }

func (p *Prober) maxDepth() int {
	if p.opts.MaxDepth > 0 {
		return p.opts.MaxDepth
	}
	return probe.DefaultMaxDepth
}

// Probe implements probe.Prober.
func (p *Prober) Probe(target string) (*probe.Result, error) {
	res := &probe.Result{Input: target}
	if err := p.resolve(res, target, 0, p.opts); err != nil {
		return nil, err
	}
	return res, nil
}

// realTarget makes the path absolute and resolves symlinks. With NoFollow only
// the directory part is resolved, so a final symlink names itself.
func realTarget(target string, noFollow bool) (string, os.FileInfo, error) {
	abs, err := filepath.Abs(target)
	if err != nil {
		return "", nil, err
	}
	if noFollow {
		dir, err := filepath.EvalSymlinks(filepath.Dir(abs))
		if err != nil {
			return "", nil, err
		}
		real := filepath.Join(dir, filepath.Base(abs))
		fi, err := os.Lstat(real)
		return real, fi, err
	}
	real, err := filepath.EvalSymlinks(abs)
	if err != nil {
		return "", nil, err
	}
	fi, err := os.Stat(real)
	return real, fi, err
}

// resolve fills res for one path. depth counts loop backing-file recursion.
func (p *Prober) resolve(res *probe.Result, target string, depth int, o probe.Options) error {
	real, fi, err := realTarget(target, o.NoFollow)
	if err != nil {
		return err
	}
	facts := probe.FromFileInfo(fi)
	res.RealPath, res.Kind = real, probe.Kind(facts)

	f, err := p.env.Sys.Open("proc/self/mountinfo")
	if err != nil {
		return fmt.Errorf("reading mountinfo: %w", err)
	}
	mounts, err := ParseMountinfo(f)
	f.Close()
	if err != nil {
		return fmt.Errorf("parsing mountinfo: %w", err)
	}
	m, ok := FindMount(mounts, real)
	if !ok {
		return fmt.Errorf("no mount found for %s", real)
	}
	ctx := &stackCtx{p: p, res: res, opts: o, depth: depth}
	p.mountElements(ctx, m, NSPath(m, real))
	probe.Finish(res, real, facts, o)
	return nil
}

// networkElement builds the native-scheme element for nfs and cifs mounts.
func networkElement(m *Mount, nsPath string) (grammar.Element, bool) {
	switch m.FSType {
	case "cifs", "smb3":
		// source is //host/share
		src := strings.TrimPrefix(strings.ReplaceAll(m.Source, `\`, "/"), "//")
		host, share, ok := strings.Cut(src, "/")
		if !ok || host == "" {
			return grammar.Element{}, false
		}
		el := grammar.Element{Type: "ns", Driver: "smb", Native: true, Authority: strings.ToLower(host),
			Name: path.Join(strings.Trim(share, "/"), nsPath)}
		for _, kv := range strings.Split(m.SuperOpts, ",") {
			if k, v, ok := strings.Cut(kv, "="); ok && (k == "username" || k == "user") && v != "" {
				el.AddFilter("cred.user", v, "mountinfo")
			}
		}
		return el, true
	case "nfs", "nfs4":
		host, export, ok := strings.Cut(m.Source, ":")
		if !ok || host == "" {
			return grammar.Element{}, false
		}
		name := strings.Trim(export, "/")
		if nsPath != "" {
			name = path.Join(name, nsPath)
		}
		return grammar.Element{Type: "ns", Driver: "nfs", Native: true, Authority: strings.ToLower(host), Name: name}, true
	}
	return grammar.Element{}, false
}

// mountElements appends the dev chain and the ns element for a mount.
func (p *Prober) mountElements(c *stackCtx, m *Mount, nsPath string) {
	res := c.res
	if el, ok := networkElement(m, nsPath); ok {
		res.Elements = append(res.Elements, el)
		return
	}

	fstype := m.FSType
	major, minor := m.Major, m.Minor
	if major == 0 && strings.HasPrefix(m.Source, "/dev/") {
		// btrfs and FUSE block file systems report an anonymous device number;
		// the source names the real node.
		if ma, mi, err := p.env.DevNumber(m.Source); err == nil {
			major, minor = ma, mi
		} else {
			c.warn("cannot resolve mount source %s: %v", m.Source, err)
		}
	}
	if fstype == "fuseblk" && major != 0 {
		if v := p.env.udevData(major, minor)["ID_FS_TYPE"]; v != "" {
			fstype = v
		}
	}

	haveDevs := false
	if major != 0 {
		devs, ok := c.devChain(major, minor, 0)
		res.Elements = append(res.Elements, devs...)
		haveDevs = ok
		if !ok {
			res.Partial = true
		}
	} else {
		c.warn("mount %s (%s, source %q) is not backed by a block device", m.Point, m.FSType, m.Source)
		res.Partial = true
	}

	driver, known := registry.NSForLinuxFS(fstype)
	if !known {
		c.warn("file system type %q is not in the registry", fstype)
		if !haveDevs {
			res.Partial = true
		}
	}
	res.Elements = append(res.Elements, grammar.Element{Type: "ns", Driver: driver, Name: nsPath})
}
