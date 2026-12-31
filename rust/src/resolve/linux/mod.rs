use std::fs::{self, File};
use std::io::{self, Read};
use std::os::unix::ffi::OsStringExt;
use std::os::unix::fs::{FileTypeExt, MetadataExt};
use std::path::{Component, Path, PathBuf};
use std::string::{String, ToString};
use std::vec::Vec;
use std::{format, vec};

use super::{Options, Resolution, annotate, finish, target};
use crate::{Element, ElementType};

mod disk;
mod mounts;
mod stack;

type Device = (u32, u32);

pub(super) fn resolve(path: &Path, options: &Options, depth: usize) -> io::Result<Resolution> {
    let (real, metadata) = target(path, options.no_follow)?;
    let mut result = Resolution::new(real, &metadata);
    let root = &options.sysroot;
    let mountinfo = read_bounded(&host(root, Path::new("/proc/self/mountinfo")), 64 << 20)
        .map_err(|error| io::Error::new(error.kind(), format!("reading mountinfo: {error}")))?;
    let mounts = mounts::parse(&mountinfo);
    let mount = mounts::find(&mounts, &result.real_path).ok_or_else(|| {
        io::Error::new(
            io::ErrorKind::NotFound,
            format!("no mount found for {}", result.real_path.display()),
        )
    })?;
    let name = mount.namespace_path(&result.real_path);
    let namespace = if let Some(network) = mount.network(&name) {
        network
    } else {
        let mut device = mount.device;
        if device.0 == 0 && mount.source.starts_with(b"/dev/") {
            let source = PathBuf::from(std::ffi::OsString::from_vec(mount.source.clone()));
            match fs::metadata(host(root, &source)) {
                Ok(stat) if stat.file_type().is_block_device() => {
                    device = (libc::major(stat.rdev()), libc::minor(stat.rdev()));
                }
                _ => result.warn(format!("cannot resolve mount source {}", source.display())),
            }
        }
        let mut kind = mount.kind.clone();
        if device.0 != 0 && kind == "fuseblk" {
            if let Some(found) = stack::udev(root, device).remove("ID_FS_TYPE") {
                kind = found;
            }
        }
        if device.0 == 0 {
            result.partial = true;
            result.warn(format!(
                "mount {} ({}, source \"{}\") is not backed by a block device",
                mount.point.display(),
                mount.kind,
                String::from_utf8_lossy(&mount.source)
            ));
        } else {
            let (chain, complete) = stack::Walker {
                options,
                depth,
                result: &mut result,
            }
            .walk(device, 0);
            result.partial = !complete;
            for element in chain {
                result.push(element);
            }
        }
        namespace(&mut result, &kind, name)
    };
    result.push(namespace);
    finish(&mut result, &metadata, Some(metadata.ino()), options, None);
    Ok(result)
}

fn namespace(result: &mut Resolution, kind: &str, name: Vec<u8>) -> Element {
    let mut driver = match kind {
        "msdos" => "vfat".to_string(),
        "ntfs3" => "ntfs".to_string(),
        kind => kind
            .chars()
            .map(|c| {
                if c.is_ascii_alphanumeric() || matches!(c, '-' | '.') {
                    c.to_ascii_lowercase()
                } else {
                    '-'
                }
            })
            .collect::<String>(),
    };
    if driver.is_empty() {
        driver = "unknown".into();
    }
    if crate::Registry::standard()
        .lookup(ElementType::Ns, &driver)
        .is_none()
    {
        result.warn(format!(
            "file system type \"{kind}\" is not in the registry"
        ));
    }
    let mut namespace = Element::new(ElementType::Ns, &driver);
    namespace.name = name;
    namespace
}

fn host(root: &Path, path: &Path) -> PathBuf {
    root.join(path.strip_prefix("/").unwrap_or(path))
}

pub(super) fn clean(path: &Path) -> PathBuf {
    let mut out = PathBuf::from("/");
    for step in path.components() {
        match step {
            Component::ParentDir => {
                out.pop();
            }
            Component::Normal(name) => out.push(name),
            _ => {}
        }
    }
    out
}

fn read_bounded(path: &Path, limit: u64) -> io::Result<Vec<u8>> {
    let mut data = vec![];
    File::open(path)?.take(limit + 1).read_to_end(&mut data)?;
    if data.len() as u64 > limit {
        return Err(io::Error::new(
            io::ErrorKind::InvalidData,
            "probe record exceeds size limit",
        ));
    }
    Ok(data)
}

fn dev_number(bytes: &[u8]) -> Option<Device> {
    let (major, minor) = std::str::from_utf8(bytes).ok()?.trim().split_once(':')?;
    Some((major.parse().ok()?, minor.parse().ok()?))
}
