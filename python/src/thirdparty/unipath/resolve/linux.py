"""Resolve a path to a unipath chain on Linux: /proc/self/mountinfo, sysfs, the udev
database and (when readable) the partition table itself. No helper programs are run
(Go: probe/linux/prober.go)."""

from __future__ import annotations

import os
from typing import Optional, Tuple

from thirdparty.unipath import registry
from thirdparty.unipath.model import Element, ElementType
from thirdparty.unipath.resolve import mountinfo
from thirdparty.unipath.resolve.common import Facts, ResolveError, ResolveOptions, ResolveResult, finish
from thirdparty.unipath.resolve.mountinfo import Mount
from thirdparty.unipath.resolve.stack import StackWalker
from thirdparty.unipath.resolve.sysfs import Env, system_env


def real_target(target: str, no_follow: bool) -> Tuple[str, os.stat_result]:
    """Make the path absolute and resolve symlinks. With no_follow only the directory
    part is resolved, so a final symlink names itself. A missing path raises OSError."""
    absolute = os.path.abspath(target)
    if no_follow:
        directory = os.path.realpath(os.path.dirname(absolute))
        real = os.path.join(directory, os.path.basename(absolute))
        return real, os.lstat(real)
    real = os.path.realpath(absolute)
    return real, os.stat(real)


def _join(*parts: str) -> str:
    """Like Go's path.Join: empty parts are skipped and the result is cleaned."""
    parts = tuple(p for p in parts if p)
    return mountinfo.clean("/".join(parts)).lstrip("/") if parts else ""


def network_element(mount: Mount, ns_path: str) -> Optional[Element]:
    """The native-scheme element for nfs and cifs mounts, or None."""
    if mount.fstype in ("cifs", "smb3"):
        source = mount.source.replace("\\", "/")
        source = source[2:] if source.startswith("//") else source
        host, slash, share = source.partition("/")
        if not slash or not host:
            return None
        element = Element(
            ElementType.NS, "smb", native=True, authority=host.lower(), name=_join(share.strip("/"), ns_path)
        )
        for option in mount.super_opts.split(","):
            key, eq, value = option.partition("=")
            if eq and key in ("username", "user") and value:
                element = element.with_filter("cred.user", value, "mountinfo")
        return element
    if mount.fstype in ("nfs", "nfs4"):
        host, colon, export = mount.source.partition(":")
        if not colon or not host:
            return None
        name = export.strip("/")
        if ns_path:
            name = _join(name, ns_path)
        return Element(ElementType.NS, "nfs", native=True, authority=host.lower(), name=name)
    return None


class LinuxProber:
    """Translates paths on a Linux system."""

    def __init__(self, options: ResolveOptions, env: Env) -> None:
        self.options = options
        self.env = env

    @classmethod
    def for_system(cls, options: ResolveOptions) -> "LinuxProber":
        return cls(options, system_env(options.sysroot))

    def probe(self, target: str) -> ResolveResult:
        res = ResolveResult(input=target)
        self.resolve(res, target, 0, self.options)
        return res

    def resolve(self, res: ResolveResult, target: str, depth: int, opts: ResolveOptions) -> None:
        """Fill res for one path. depth counts loop backing-file recursion."""
        real, st = real_target(target, opts.no_follow)
        facts = Facts.from_stat(st)
        res.real_path, res.kind = real, facts.kind

        try:
            with self.env.open_text("proc/self/mountinfo") as handle:
                mounts = mountinfo.parse(handle)
        except OSError as err:
            raise ResolveError("reading mountinfo: %s" % err) from None
        mount = mountinfo.find_mount(mounts, real)
        if mount is None:
            raise ResolveError("no mount found for %s" % real)
        walker = StackWalker(self.env, res, opts, depth, self.resolve)
        self.mount_elements(walker, mount, mountinfo.ns_path(mount, real))
        finish(res, real, facts, opts)

    def mount_elements(self, walker: StackWalker, mount: Mount, ns_path: str) -> None:
        """Append the dev chain and the ns element for a mount."""
        res = walker.res
        network = network_element(mount, ns_path)
        if network is not None:
            res.elements.append(network)
            return

        fstype = mount.fstype
        major, minor = mount.major, mount.minor
        if major == 0 and mount.source.startswith("/dev/"):
            # btrfs and FUSE block file systems report an anonymous device number;
            # the source names the real node.
            try:
                major, minor = self.env.dev_number(mount.source)
            except OSError as err:
                walker.warn("cannot resolve mount source %s: %s" % (mount.source, err))
        if fstype == "fuseblk" and major != 0:
            fstype = self.env.udev_data(major, minor).get("ID_FS_TYPE") or fstype

        have_devices = False
        if major != 0:
            devices, ok = walker.dev_chain(major, minor, 0)
            res.elements.extend(devices)
            have_devices = ok
            if not ok:
                res.partial = True
        else:
            walker.warn(
                'mount %s (%s, source "%s") is not backed by a block device'
                % (mount.point, mount.fstype, mount.source)
            )
            res.partial = True

        driver, known = registry.ns_for_linux_fs(fstype)
        if not known:
            walker.warn('file system type "%s" is not in the registry' % fstype)
            if not have_devices:
                res.partial = True
        res.elements.append(Element(ElementType.NS, driver, name=ns_path))
