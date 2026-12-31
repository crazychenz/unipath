use std::ffi::OsString;
use std::os::unix::ffi::{OsStrExt, OsStringExt};
use std::path::{Path, PathBuf};
use std::string::{String, ToString};
use std::vec::Vec;

use super::{Device, annotate, clean, dev_number};
use crate::{Element, ElementType};

pub(super) struct Mount {
    pub device: Device,
    pub root: PathBuf,
    pub point: PathBuf,
    pub kind: String,
    pub source: Vec<u8>,
    options: Vec<u8>,
}

fn decode(value: &[u8]) -> Vec<u8> {
    let mut bytes = Vec::with_capacity(value.len());
    let mut index = 0;
    while index < value.len() {
        if let Some([b'\\', a @ b'0'..=b'3', b @ b'0'..=b'7', c @ b'0'..=b'7']) =
            value.get(index..index + 4)
        {
            bytes.push((a - b'0') * 64 + (b - b'0') * 8 + (c - b'0'));
            index += 4;
        } else {
            bytes.push(value[index]);
            index += 1;
        }
    }
    bytes
}

pub(super) fn parse(data: &[u8]) -> Vec<Mount> {
    data.split(|&b| b == b'\n')
        .filter_map(|line| {
            let parts: Vec<_> = line
                .split(|b| b.is_ascii_whitespace())
                .filter(|part| !part.is_empty())
                .collect();
            let delimiter = parts.iter().position(|part| *part == b"-")?;
            if delimiter < 6 || parts.len() < delimiter + 4 {
                return None;
            }
            Some(Mount {
                device: dev_number(parts[2])?,
                root: PathBuf::from(OsString::from_vec(decode(parts[3]))),
                point: PathBuf::from(OsString::from_vec(decode(parts[4]))),
                kind: std::str::from_utf8(parts[delimiter + 1]).ok()?.to_string(),
                source: decode(parts[delimiter + 2]),
                options: decode(parts[delimiter + 3]),
            })
        })
        .collect()
}

pub(super) fn find<'a>(mounts: &'a [Mount], path: &Path) -> Option<&'a Mount> {
    mounts
        .iter()
        .filter(|mount| path.starts_with(&mount.point))
        .max_by_key(|mount| mount.point.components().count())
}

impl Mount {
    pub fn namespace_path(&self, path: &Path) -> Vec<u8> {
        let suffix = path
            .strip_prefix(&self.point)
            .expect("selected mount contains path");
        let name = clean(&self.root.join(suffix));
        name.as_os_str()
            .as_bytes()
            .strip_prefix(b"/")
            .unwrap_or(name.as_os_str().as_bytes())
            .to_vec()
    }

    pub fn network(&self, path: &[u8]) -> Option<Element> {
        let (driver, authority, base) = match self.kind.as_str() {
            "cifs" | "smb3" => {
                let source: Vec<u8> = self
                    .source
                    .iter()
                    .map(|&b| if b == b'\\' { b'/' } else { b })
                    .collect();
                let source = source.strip_prefix(b"//").unwrap_or(&source);
                let index = source.iter().position(|&b| b == b'/')?;
                (
                    "smb",
                    source[..index].to_vec(),
                    source[index + 1..].to_vec(),
                )
            }
            "nfs" | "nfs4" => {
                let index = if self.source.starts_with(b"[") {
                    self.source.windows(2).position(|bytes| bytes == b"]:")? + 1
                } else {
                    self.source.iter().position(|&b| b == b':')?
                };
                (
                    "nfs",
                    self.source[..index].to_vec(),
                    self.source[index + 1..].to_vec(),
                )
            }
            _ => return None,
        };
        if authority.is_empty() {
            return None;
        }
        let mut base_path = PathBuf::from(OsString::from_vec(base));
        base_path.push(OsString::from_vec(path.to_vec()));
        let normalized = clean(&base_path);
        let mut element = Element::new(ElementType::Ns, driver);
        element.native = true;
        element.authority = authority.to_ascii_lowercase();
        element.name = normalized
            .as_os_str()
            .as_bytes()
            .strip_prefix(b"/")
            .unwrap_or(normalized.as_os_str().as_bytes())
            .to_vec();
        if driver == "smb" {
            for pair in self.options.split(|&b| b == b',') {
                if let Some(value) = pair
                    .strip_prefix(b"username=")
                    .or_else(|| pair.strip_prefix(b"user="))
                {
                    if !value.is_empty() {
                        annotate(&mut element, b"cred.user", value, "mountinfo");
                    }
                }
            }
        }
        Some(element)
    }
}
