//! Percent-encoding rules (README section 3). Unreserved bytes are never encoded, hex is
//! upper case, and each context has its own set of bytes that may stay literal. A raw `#`
//! is always encoded (chain separator) and so is `'` (shell single quotes).

use alloc::string::String;
use alloc::vec::Vec;

const UPPER_HEX: &[u8; 16] = b"0123456789ABCDEF";

fn unreserved(c: u8) -> bool {
    c.is_ascii_alphanumeric() || matches!(c, b'-' | b'.' | b'_' | b'~')
}

/// Name part of an element path. `:` stays literal (NTFS `name:stream`).
pub fn path_allowed(c: u8) -> bool {
    unreserved(c) || b"/:@!$&()*+,;=".contains(&c)
}

/// Query keys and values.
pub fn query_allowed(c: u8) -> bool {
    unreserved(c) || b"/:@,!$()*;".contains(&c)
}

/// `host[:port]` or bucket of a remote element.
pub fn authority_allowed(c: u8) -> bool {
    unreserved(c) || b":!$&()*+,;=[]".contains(&c)
}

/// Percent-encode every byte that `allowed` rejects, appending to `out`.
pub fn encode_into(out: &mut String, bytes: &[u8], allowed: fn(u8) -> bool) {
    for &b in bytes {
        if allowed(b) {
            out.push(b as char);
        } else {
            out.push('%');
            out.push(UPPER_HEX[(b >> 4) as usize] as char);
            out.push(UPPER_HEX[(b & 15) as usize] as char);
        }
    }
}

pub fn encode(bytes: &[u8], allowed: fn(u8) -> bool) -> String {
    let mut s = String::with_capacity(bytes.len());
    encode_into(&mut s, bytes, allowed);
    s
}

fn unhex(c: u8) -> Option<u8> {
    (c as char).to_digit(16).map(|d| d as u8)
}

/// Reverse percent-encoding. A truncated or non-hex escape is `None`.
pub fn decode(text: &[u8]) -> Option<Vec<u8>> {
    let mut out = Vec::with_capacity(text.len());
    let mut i = 0;
    while i < text.len() {
        if text[i] != b'%' {
            out.push(text[i]);
            i += 1;
            continue;
        }
        let hi = unhex(*text.get(i + 1)?)?;
        let lo = unhex(*text.get(i + 2)?)?;
        out.push(hi << 4 | lo);
        i += 3;
    }
    Some(out)
}
