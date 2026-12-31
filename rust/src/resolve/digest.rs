use std::format;
use std::fs::{File, Metadata};
use std::io::{self, Read};
use std::path::Path;
use std::string::{String, ToString};
use std::vec;
use std::vec::Vec;

use sha2::Digest;

use super::{Options, open_read};
use crate::hash::{HashEntry, format_entries};

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Algorithm {
    Md5,
    Sha1,
    Sha256,
    Sha512,
    Crc32,
}

impl Algorithm {
    pub fn from_name(name: &str) -> Option<Self> {
        Some(match name {
            "md5" => Self::Md5,
            "sha1" => Self::Sha1,
            "sha256" => Self::Sha256,
            "sha512" => Self::Sha512,
            "crc32" => Self::Crc32,
            _ => return None,
        })
    }

    pub fn name(self) -> &'static str {
        match self {
            Self::Md5 => "md5",
            Self::Sha1 => "sha1",
            Self::Sha256 => "sha256",
            Self::Sha512 => "sha512",
            Self::Crc32 => "crc32",
        }
    }
}

enum State {
    Md5(md5::Md5),
    Sha1(sha1::Sha1),
    Sha256(sha2::Sha256),
    Sha512(sha2::Sha512),
    Crc32(crc32fast::Hasher),
}

impl State {
    fn new(algorithm: Algorithm) -> Self {
        match algorithm {
            Algorithm::Md5 => Self::Md5(md5::Md5::new()),
            Algorithm::Sha1 => Self::Sha1(sha1::Sha1::new()),
            Algorithm::Sha256 => Self::Sha256(sha2::Sha256::new()),
            Algorithm::Sha512 => Self::Sha512(sha2::Sha512::new()),
            Algorithm::Crc32 => Self::Crc32(crc32fast::Hasher::new()),
        }
    }

    fn update(&mut self, bytes: &[u8]) {
        match self {
            Self::Md5(state) => state.update(bytes),
            Self::Sha1(state) => state.update(bytes),
            Self::Sha256(state) => state.update(bytes),
            Self::Sha512(state) => state.update(bytes),
            Self::Crc32(state) => state.update(bytes),
        }
    }

    fn finish(self) -> String {
        match self {
            Self::Md5(state) => hex(&state.finalize()),
            Self::Sha1(state) => hex(&state.finalize()),
            Self::Sha256(state) => hex(&state.finalize()),
            Self::Sha512(state) => hex(&state.finalize()),
            Self::Crc32(state) => format!("{:08x}", state.finalize()),
        }
    }
}

fn hex(bytes: &[u8]) -> String {
    use std::fmt::Write;
    let mut result = String::with_capacity(bytes.len() * 2);
    for byte in bytes {
        write!(result, "{byte:02x}").expect("writing to String");
    }
    result
}

fn same_file(a: &Metadata, b: &Metadata) -> bool {
    #[cfg(unix)]
    {
        use std::os::unix::fs::MetadataExt;
        if (a.dev(), a.ino(), a.ctime(), a.ctime_nsec())
            != (b.dev(), b.ino(), b.ctime(), b.ctime_nsec())
        {
            return false;
        }
    }
    a.is_file() && b.is_file() && a.len() == b.len() && a.modified().ok() == b.modified().ok()
}

pub(super) fn hash_path(
    path: &Path,
    metadata: &Metadata,
    options: &Options,
    source: Option<&File>,
) -> io::Result<String> {
    let mut file = open_read(path)
        .map_err(|e| io::Error::new(e.kind(), format!("cannot open for hashing: {e}")))?;
    #[cfg(windows)]
    if let Some(source) = source {
        if super::windows::identity(source)? != super::windows::identity(&file)? {
            return Err(io::Error::other(
                "file changed before hashing, hash omitted",
            ));
        }
    }
    #[cfg(not(windows))]
    let _ = source;
    let before = file.metadata()?;
    if !same_file(metadata, &before) {
        return Err(io::Error::other(
            "file changed before hashing, hash omitted",
        ));
    }
    let mut states = Vec::new();
    for &algorithm in &options.algorithms {
        if !states.iter().any(|&(id, _)| id == algorithm) {
            states.push((algorithm, State::new(algorithm)));
        }
    }
    let mut buffer = vec![0; 1024 * 1024];
    let maximum = before.len().saturating_add(1);
    let mut remaining = maximum;
    while remaining > 0 {
        let chunk = buffer
            .len()
            .min(usize::try_from(remaining).unwrap_or(usize::MAX));
        let count = match file.read(&mut buffer[..chunk]) {
            Ok(0) => break,
            Ok(count) => count,
            Err(error) if error.kind() == io::ErrorKind::Interrupted => continue,
            Err(error) => return Err(error),
        };
        remaining -= count as u64;
        for (_, state) in &mut states {
            state.update(&buffer[..count]);
        }
    }
    let size = maximum - remaining;
    if size != before.len() || !same_file(&before, &file.metadata()?) {
        return Err(io::Error::other(format!(
            "file changed while hashing (read {size} bytes, size was {}), hash omitted",
            before.len()
        )));
    }
    let entries: Vec<_> = states
        .into_iter()
        .map(|(algorithm, state)| HashEntry {
            algorithm: algorithm.name().to_string(),
            value: state.finish(),
            length: None,
            offset: None,
        })
        .collect();
    Ok(format_entries(&entries).expect("algorithms are unique"))
}
