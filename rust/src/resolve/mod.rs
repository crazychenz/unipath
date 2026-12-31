//! Resolve local paths through native host APIs without spawning a command.
#[cfg(target_os = "linux")]
use std::fs;
use std::fs::{File, Metadata, OpenOptions};
use std::io;
use std::path::{Path, PathBuf};
use std::string::{String, ToString};
use std::time::UNIX_EPOCH;
use std::vec::Vec;
use std::{format, vec};

use crate::{Chain, Element, ElementType, Filter, Item};

mod digest;
pub use digest::Algorithm;
#[cfg(target_os = "linux")]
mod linux;
#[cfg(windows)]
#[allow(unsafe_code)]
mod windows;

#[derive(Clone, Debug)]
pub struct Options {
    pub no_follow: bool,
    pub no_hash: bool,
    pub algorithms: Vec<Algorithm>,
    /// Zero means unlimited.
    pub max_bytes: u64,
    /// Root for Linux probe files (proc, sys, run and dev).
    pub sysroot: PathBuf,
    /// Zero selects the default loop nesting limit.
    pub max_depth: usize,
}

impl Default for Options {
    fn default() -> Self {
        Self {
            no_follow: false,
            no_hash: false,
            algorithms: vec![Algorithm::Sha256],
            max_bytes: 0,
            sysroot: PathBuf::from("/"),
            max_depth: 0,
        }
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Level {
    Info,
    Warn,
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Diagnostic {
    pub level: Level,
    pub message: String,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Kind {
    File,
    Directory,
    Other,
}

#[derive(Clone, Debug)]
pub struct Resolution {
    pub real_path: PathBuf,
    pub kind: Kind,
    pub chain: Chain,
    pub partial: bool,
    pub diagnostics: Vec<Diagnostic>,
}

impl Resolution {
    fn note(&mut self, level: Level, message: impl Into<String>) {
        self.diagnostics.push(Diagnostic {
            level,
            message: message.into(),
        });
    }

    fn warn(&mut self, message: impl Into<String>) {
        self.note(Level::Warn, message);
    }

    fn push(&mut self, element: Element) {
        self.chain.0.push(Item::Element(element));
    }

    fn new(real_path: PathBuf, metadata: &Metadata) -> Self {
        let kind = if metadata.is_file() {
            Kind::File
        } else if metadata.is_dir() {
            Kind::Directory
        } else {
            Kind::Other
        };
        Self {
            real_path,
            kind,
            chain: Chain::default(),
            partial: false,
            diagnostics: Vec::new(),
        }
    }
}

/// Resolve a path. Missing intermediate devices produce a partial chain.
pub fn resolve(path: impl AsRef<Path>, options: &Options) -> io::Result<Resolution> {
    #[cfg(target_os = "linux")]
    return linux::resolve(path.as_ref(), options, 0);
    #[cfg(windows)]
    return windows::resolve(path.as_ref(), options);
    #[cfg(not(any(target_os = "linux", windows)))]
    {
        let _ = (path, options);
        Err(io::Error::new(
            io::ErrorKind::Unsupported,
            "unsupported platform",
        ))
    }
}

#[cfg(target_os = "linux")]
fn target(path: &Path, no_follow: bool) -> io::Result<(PathBuf, Metadata)> {
    let path = linux::clean(&std::path::absolute(path)?);
    if !no_follow {
        let real = fs::canonicalize(&path)?;
        let metadata = fs::metadata(&real)?;
        return Ok((real, metadata));
    }
    let real = match (path.parent(), path.file_name()) {
        (Some(parent), Some(name)) => fs::canonicalize(parent)?.join(name),
        _ => fs::canonicalize(path)?,
    };
    let metadata = fs::symlink_metadata(&real)?;
    Ok((real, metadata))
}

fn annotate(element: &mut Element, key: &[u8], value: impl AsRef<[u8]>, source: &'static str) {
    element
        .filters
        .extend(Filter::new(key, value.as_ref()).map(|filter| filter.with_source(source)));
}

fn finish(
    result: &mut Resolution,
    metadata: &Metadata,
    inode: Option<u64>,
    options: &Options,
    source: Option<&File>,
) {
    let Some(Item::Element(namespace)) = result.chain.0.last_mut() else {
        return;
    };
    if let Some(inode) = inode {
        annotate(namespace, b"is.inode", inode.to_string(), "stat");
    }
    if let Ok(modified) = metadata.modified() {
        let nanos = match modified.duration_since(UNIX_EPOCH) {
            Ok(duration) => duration.as_nanos() as i128,
            Err(error) => -(error.duration().as_nanos() as i128),
        };
        let value = if namespace.driver == "ntfs" {
            nanos.div_euclid(100) + 116_444_736_000_000_000
        } else {
            nanos.div_euclid(1_000_000_000)
        };
        annotate(namespace, b"is.mtime", value.to_string(), "stat");
    }
    if result.kind != Kind::File {
        if result.kind == Kind::Other {
            result.note(
                Level::Info,
                "target is not a regular file or directory; no content facts",
            );
        }
        return;
    }
    let mut content = Element::new(ElementType::Dat, "");
    if options.no_hash {
        result.note(Level::Info, "hashing disabled: no hash");
    } else if options.max_bytes > 0 && metadata.len() > options.max_bytes {
        result.note(
            Level::Info,
            format!(
                "file is {} bytes, above --max-bytes: no hash",
                metadata.len()
            ),
        );
    } else {
        match digest::hash_path(&result.real_path, metadata, options, source) {
            Ok(value) => annotate(&mut content, b"is.hash", value, "read"),
            Err(error) => result.warn(error.to_string()),
        }
    }
    annotate(&mut content, b"is.size", metadata.len().to_string(), "stat");
    result.push(content);
}

fn open_read(path: &Path) -> io::Result<File> {
    let mut options = OpenOptions::new();
    options.read(true);
    #[cfg(unix)]
    {
        use std::os::unix::fs::OpenOptionsExt;
        options.custom_flags(libc::O_NOFOLLOW | libc::O_NONBLOCK);
    }
    #[cfg(windows)]
    {
        use std::os::windows::fs::OpenOptionsExt;
        use windows_sys::Win32::Storage::FileSystem::FILE_FLAG_OPEN_REPARSE_POINT;
        options.custom_flags(FILE_FLAG_OPEN_REPARSE_POINT);
    }
    options.open(path)
}
