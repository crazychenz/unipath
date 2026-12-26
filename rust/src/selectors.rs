//! Selector rules of the pparse additions (PPARSE-DRAFT.md): `dat+slice`, `ns+pparse` and
//! references in `id.*` values. Entity identity (UUIDs) is not here.

use crate::{Chain, Element, ElementType, Registry, parse_chain};
use alloc::vec::Vec;

/// A non-negative decimal integer in canonical spelling that fits in 64 bits.
fn is_decimal(s: &[u8]) -> bool {
    if s.is_empty() || !s.iter().all(u8::is_ascii_digit) || (s[0] == b'0' && s.len() > 1) {
        return false;
    }
    s.len() < 20 || (s.len() == 20 && s <= b"18446744073709551615")
}

fn is_digest(s: &[u8]) -> bool {
    s.len() == 64 && s.iter().all(|c| matches!(c, b'0'..=b'9' | b'a'..=b'f'))
}

fn filter_values<'a>(e: &'a Element, key: &[u8]) -> Vec<&'a [u8]> {
    e.filters.iter().filter(|f| f.key() == key).map(|f| f.value.as_slice()).collect()
}

/// Why an element breaks a selector rule. Stable codes, formatted by the caller.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Problem {
    SlicePath,
    SliceKeys,
    SliceNumber,
    PparseNativeKeys,
    PparsePath,
    PparseIdentifier,
    PparseFixed,
}

/// The first rule the element breaks. Only `dat+slice` and `ns+pparse` have rules.
pub fn check_selector(e: &Element) -> Option<Problem> {
    if e.native {
        return None;
    }
    match (e.type_, e.driver.as_str()) {
        (ElementType::Dat, "slice") => {
            if !e.name.is_empty() {
                return Some(Problem::SlicePath);
            }
            let has = |k: &[u8]| e.native_keys.iter().filter(|p| p.key == k).count() == 1;
            if e.native_keys.len() != 2 || !has(b"offset") || !has(b"length") {
                return Some(Problem::SliceKeys);
            }
            if e.native_keys.iter().any(|p| !p.value.as_deref().is_some_and(is_decimal)) {
                return Some(Problem::SliceNumber);
            }
            None
        }
        (ElementType::Ns, "pparse") => {
            if !e.native_keys.is_empty() {
                return Some(Problem::PparseNativeKeys);
            }
            if !e.name.is_empty() && !e.name.split(|&b| b == b'/').all(is_decimal) {
                return Some(Problem::PparsePath);
            }
            for key in [&b"id.parser"[..], b"id.pversion"] {
                let v = filter_values(e, key);
                if v.len() != 1 || v[0].is_empty() {
                    return Some(Problem::PparseIdentifier);
                }
            }
            let fixed = filter_values(e, b"id.fixed");
            if fixed.len() > 1 || fixed.first().is_some_and(|f| !is_digest(f)) {
                return Some(Problem::PparseFixed);
            }
            None
        }
        _ => None,
    }
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub enum ReferenceKind {
    /// A complete unipath, parsed.
    Absolute(Chain),
    /// A path with no scheme, resolved against a base the driver defines.
    Relative,
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Reference {
    pub key: Vec<u8>,
    pub value: Vec<u8>,
    pub kind: ReferenceKind,
}

fn has_scheme(v: &[u8]) -> bool {
    let n = v.iter().take_while(|c| c.is_ascii_alphanumeric() || matches!(c, b'+' | b'.' | b'-')).count();
    n > 0 && v[0].is_ascii_alphabetic() && v.get(n) == Some(&b':')
}

/// The `id.*` values the registry declares as references for the element's driver. `None` if an
/// absolute reference does not parse.
pub fn references(e: &Element, reg: &Registry, strict: bool) -> Option<Vec<Reference>> {
    let Some(driver) = reg.lookup(e.type_, &e.driver) else { return Some(Vec::new()) };
    let mut out = Vec::new();
    for f in &e.filters {
        if !driver.references.iter().any(|k| k.as_bytes() == f.key()) {
            continue;
        }
        let kind = if has_scheme(&f.value) {
            let text = core::str::from_utf8(&f.value).ok()?;
            ReferenceKind::Absolute(parse_chain(text, reg, strict).ok()?)
        } else {
            ReferenceKind::Relative
        };
        out.push(Reference { key: f.key().to_vec(), value: f.value.clone(), kind });
    }
    Some(out)
}
