//! Parse unipath strings (README section 3): canonical and brief forms.

use crate::encode::decode;
use crate::hash::expand_brief_hash;
use crate::registry::Registry;
use crate::{Anchor, Chain, Element, ElementType, Filter, Item, Param, is_reserved};
use alloc::string::String;
use alloc::vec::Vec;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum ErrorKind {
    EmptyChain,
    NotAnElement,
    MissingDriver,
    NativeWithTypePrefix,
    TypeNeedsDriver,
    AmbiguousDriver,
    UnknownScheme,
    BadEscape,
    PathNeedsSlash,
    EmptyQueryItem,
    FilterNeedsValue,
    BadFilterKey,
    AnchorHasQuery,
    BadAnchorUuid,
    BadAnchorHost,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct ParseError {
    pub kind: ErrorKind,
    /// The element number within a chain.
    pub index: Option<usize>,
}

fn err<T>(kind: ErrorKind) -> Result<T, ParseError> {
    Err(ParseError { kind, index: None })
}

fn dec(s: &str) -> Result<Vec<u8>, ParseError> {
    decode(s.as_bytes()).ok_or(ParseError { kind: ErrorKind::BadEscape, index: None })
}

fn is_scheme(s: &str) -> bool {
    let b = s.as_bytes();
    b.first().is_some_and(|c| c.is_ascii_alphabetic())
        && b.iter().all(|c| c.is_ascii_alphanumeric() || matches!(c, b'+' | b'.' | b'-'))
}

fn is_uuid(s: &str) -> bool {
    let b = s.as_bytes();
    b.len() == 36
        && b.iter().enumerate().all(|(i, c)| match i {
            8 | 13 | 18 | 23 => *c == b'-',
            _ => c.is_ascii_digit() || (b'a'..=b'f').contains(c),
        })
}

fn is_dns_name(s: &str) -> bool {
    !s.is_empty()
        && s.split('.').all(|l| {
            let b = l.as_bytes();
            !b.is_empty()
                && b[0].is_ascii_alphanumeric()
                && b[b.len() - 1].is_ascii_alphanumeric()
                && b.iter().all(|c| c.is_ascii_alphanumeric() || *c == b'-')
        })
}

fn parse_anchor(text: &str) -> Result<Anchor, ParseError> {
    let rest = &text["unipath://".len()..];
    if rest.contains('?') {
        return err(ErrorKind::AnchorHasQuery);
    }
    let (hostpart, path) = match rest.find('/') {
        Some(i) => (&rest[..i], Some(&rest[i + 1..])),
        None => (rest, None),
    };
    let Some((uuid, host)) = hostpart.split_once('.') else { return err(ErrorKind::BadAnchorUuid) };
    if !is_uuid(uuid) {
        return err(ErrorKind::BadAnchorUuid);
    }
    if !is_dns_name(host) {
        return err(ErrorKind::BadAnchorHost);
    }
    Ok(Anchor {
        uuid: uuid.into(),
        host: host.to_ascii_lowercase(),
        name: match path {
            Some(p) => dec(p)?,
            None => Vec::new(),
        },
    })
}

/// Work out (type, driver, native) from the scheme text.
fn resolve_scheme(scheme: &str, reg: &Registry, strict: bool) -> Result<(ElementType, String, bool), ParseError> {
    if let Some((head, tail)) = scheme.split_once('+') {
        if let Some(t) = ElementType::from_name(head) {
            if tail.is_empty() {
                return err(ErrorKind::MissingDriver);
            }
            if reg.lookup(t, tail).is_some_and(|d| d.native) {
                return err(ErrorKind::NativeWithTypePrefix);
            }
            return Ok((t, tail.into(), false));
        }
    }
    if scheme == "dat" {
        return Ok((ElementType::Dat, String::new(), false));
    }
    if ElementType::from_name(scheme).is_some() {
        return err(ErrorKind::TypeNeedsDriver);
    }
    let found = reg.find_by_name(scheme);
    match found.len() {
        1 => Ok((found[0].type_, scheme.into(), found[0].native)),
        0 if strict => err(ErrorKind::UnknownScheme),
        0 => Ok((ElementType::Ns, scheme.into(), true)),
        _ => err(ErrorKind::AmbiguousDriver),
    }
}

type Query = (Vec<Param>, Vec<Filter>);

fn parse_query(query: &str) -> Result<Query, ParseError> {
    let (mut params, mut filters) = (Vec::new(), Vec::new());
    for part in query.split('&') {
        if part.is_empty() {
            return err(ErrorKind::EmptyQueryItem);
        }
        let (raw_key, raw_value) = match part.split_once('=') {
            Some((k, v)) => (k, Some(v)),
            None => (part, None),
        };
        let key = dec(raw_key)?;
        let value = raw_value.map(dec).transpose()?;
        if key.starts_with(b"~") {
            params.push(Param { key: key[1..].to_vec(), value }); // exactly one '~' removed
        } else if is_reserved(&key) {
            let Some(mut value) = value else { return err(ErrorKind::FilterNeedsValue) };
            if key == b"is.hash" {
                value = expand_brief_hash(&value);
            }
            let Some(f) = Filter::new(&key, &value) else { return err(ErrorKind::BadFilterKey) };
            filters.push(f);
        } else {
            params.push(Param { key, value });
        }
    }
    Ok((params, filters))
}

/// Parse one element string (canonical or brief). `strict` rejects schemes the registry
/// does not know; otherwise they are kept as opaque native elements.
pub fn parse_element(text: &str, reg: &Registry, strict: bool) -> Result<Item, ParseError> {
    if text.starts_with("unipath://") {
        return parse_anchor(text).map(Item::Anchor);
    }
    let colon = match text.find(':') {
        Some(c) if c > 0 && is_scheme(&text[..c]) => c,
        _ => return err(ErrorKind::NotAnElement),
    };
    let scheme = text[..colon].to_ascii_lowercase();
    let (type_, driver, native) = resolve_scheme(&scheme, reg, strict)?;

    let after = &text[colon + 1..];
    let (mut rest, query) = match after.split_once('?') {
        Some((r, q)) => (r, Some(q)),
        None => (after, None),
    };
    let mut authority = Vec::new();
    // Only a native scheme has an authority. For every other element the first '/' is the
    // delimiter and the rest is the name, so "//etc/passwd" is the name "/etc/passwd".
    if native && rest.starts_with("//") {
        let end = rest[2..].find('/').map(|i| i + 2);
        let (raw, tail) = match end {
            Some(e) => (&rest[2..e], &rest[e..]),
            None => (&rest[2..], ""),
        };
        authority = dec(raw)?;
        rest = tail;
    }
    if !rest.is_empty() && !rest.starts_with('/') {
        return err(ErrorKind::PathNeedsSlash);
    }
    let name = if rest.is_empty() { Vec::new() } else { dec(&rest[1..])? };
    let (native_keys, filters) = match query {
        Some(q) => parse_query(q)?,
        None => (Vec::new(), Vec::new()),
    };
    let mut e = Element { type_, driver, native, authority, name, native_keys, filters };
    if native && matches!(e.driver.as_str(), "smb" | "nfs") {
        // Host names compare case-insensitively, so write them in lower case.
        e.authority.make_ascii_lowercase();
    }
    Ok(Item::Element(e))
}

/// Parse a sequence of element strings into a chain.
pub fn parse_elements<S: AsRef<str>>(items: &[S], reg: &Registry, strict: bool) -> Result<Chain, ParseError> {
    let mut out = Vec::with_capacity(items.len());
    for (index, s) in items.iter().enumerate() {
        out.push(parse_element(s.as_ref(), reg, strict).map_err(|e| ParseError { index: Some(index), ..e })?);
    }
    Ok(Chain(out))
}

/// Parse a single string with elements joined by `#`.
pub fn parse_chain(text: &str, reg: &Registry, strict: bool) -> Result<Chain, ParseError> {
    if text.is_empty() {
        return err(ErrorKind::EmptyChain);
    }
    let parts: Vec<&str> = text.split('#').collect();
    parse_elements(&parts, reg, strict)
}

/// Failure to decode an array of element strings or parse one of its members.
#[cfg(feature = "json")]
#[derive(Debug)]
pub enum JsonError {
    Json(serde_json::Error),
    Path(ParseError),
}

/// Parse a JSON array of canonical or brief element strings.
#[cfg(feature = "json")]
pub fn parse_json(text: &str, registry: &Registry, strict: bool) -> Result<Chain, JsonError> {
    let items: Vec<String> = serde_json::from_str(text).map_err(JsonError::Json)?;
    parse_elements(&items, registry, strict).map_err(JsonError::Path)
}
