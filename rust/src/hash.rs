//! `is.hash` values (README section 5): `algo:length:offset:value,...`. An empty length
//! means "to the end of the stream", an empty offset means 0. Brief form is `algo:value`.

use alloc::string::String;
use alloc::vec::Vec;

/// One entry; `None` length and offset are the defaults.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct HashEntry {
    pub algorithm: String,
    pub value: String,
    pub length: Option<u64>,
    pub offset: Option<u64>,
}

fn push_num(s: &mut String, n: Option<u64>) {
    if let Some(n) = n {
        let mut digits = [0u8; 20];
        let mut i = digits.len();
        let mut v = n;
        loop {
            i -= 1;
            digits[i] = b'0' + (v % 10) as u8;
            v /= 10;
            if v == 0 {
                break;
            }
        }
        for d in &digits[i..] {
            s.push(*d as char);
        }
    }
}

impl HashEntry {
    pub fn text(&self) -> String {
        let mut s = String::new();
        s.push_str(&self.algorithm);
        s.push(':');
        push_num(&mut s, self.length);
        s.push(':');
        push_num(&mut s, self.offset);
        s.push(':');
        s.push_str(&self.value);
        s
    }
}

/// Canonical `is.hash` value: sorted, each (algorithm, length, offset) once.
/// `None` if an entry repeats.
pub fn format_entries(entries: &[HashEntry]) -> Option<String> {
    let mut v: Vec<&HashEntry> = entries.iter().collect();
    v.sort_by(|a, b| {
        (&a.algorithm, a.length.map_or(-1i128, i128::from), a.offset.unwrap_or(0))
            .cmp(&(&b.algorithm, b.length.map_or(-1i128, i128::from), b.offset.unwrap_or(0)))
    });
    for w in v.windows(2) {
        if (&w[0].algorithm, w[0].length, w[0].offset) == (&w[1].algorithm, w[1].length, w[1].offset) {
            return None;
        }
    }
    let mut out = String::new();
    for (i, e) in v.iter().enumerate() {
        if i > 0 {
            out.push(',');
        }
        out.push_str(&e.text());
    }
    Some(out)
}

fn map_entries(value: &[u8], f: impl Fn(&[&[u8]]) -> Option<Vec<u8>>) -> Vec<u8> {
    let mut out = Vec::with_capacity(value.len());
    for (i, part) in value.split(|&b| b == b',').enumerate() {
        if i > 0 {
            out.push(b',');
        }
        let fields: Vec<&[u8]> = part.split(|&b| b == b':').collect();
        match f(&fields) {
            Some(v) => out.extend_from_slice(&v),
            None => out.extend_from_slice(part),
        }
    }
    out
}

/// Shorten entries with default length and offset to `algo:value`.
pub fn brief_hash(value: &[u8]) -> Vec<u8> {
    map_entries(value, |f| {
        (f.len() == 4 && f[1].is_empty() && f[2].is_empty() && !f[3].is_empty()).then(|| {
            let mut v = f[0].to_vec();
            v.push(b':');
            v.extend_from_slice(f[3]);
            v
        })
    })
}

/// Inverse of [`brief_hash`]: `algo:value` becomes `algo:::value`.
pub fn expand_brief_hash(value: &[u8]) -> Vec<u8> {
    map_entries(value, |f| {
        (f.len() == 2).then(|| {
            let mut v = f[0].to_vec();
            v.extend_from_slice(b":::");
            v.extend_from_slice(f[1]);
            v
        })
    })
}
