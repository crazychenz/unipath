//! Canonical and brief rendering (README sections 3 and 4).

use crate::encode::{authority_allowed, encode_into, path_allowed, query_allowed};
use crate::hash::brief_hash;
use crate::registry::Rules;
use crate::{Anchor, Chain, Element, Form, Item, is_reserved};
use alloc::string::String;
use alloc::vec::Vec;

/// The scheme part: a native scheme name, `dat`, `driver` or `type+driver`.
pub fn scheme(e: &Element, form: Form, rules: &dyn Rules) -> String {
    if e.native {
        return e.driver.clone();
    }
    if e.driver.is_empty() {
        return e.type_.name().into();
    }
    if form == Form::Brief && rules.single_output(e.type_, &e.driver) {
        return e.driver.clone();
    }
    let mut s = String::from(e.type_.name());
    s.push('+');
    s.push_str(&e.driver);
    s
}

/// A native key that looks reserved, or starts with `~`, gets one extra `~`.
fn push_native_key(out: &mut String, key: &[u8]) {
    if is_reserved(key) || key.starts_with(b"~") {
        out.push('~');
    }
    encode_into(out, key, query_allowed);
}

pub fn render_element(e: &Element, form: Form, rules: &dyn Rules) -> String {
    let mut out = scheme(e, form, rules);
    out.push(':');
    if !e.authority.is_empty() {
        out.push_str("//");
        encode_into(&mut out, &e.authority, authority_allowed);
    }
    if !e.name.is_empty() || !e.authority.is_empty() || form == Form::Canonical {
        out.push('/');
    }
    encode_into(&mut out, &e.name, path_allowed);

    let mut first = true;
    let mut sep = |out: &mut String| {
        out.push(if first { '?' } else { '&' });
        first = false;
    };
    for p in &e.native_keys {
        sep(&mut out);
        push_native_key(&mut out, &p.key);
        if let Some(v) = &p.value {
            out.push('=');
            encode_into(&mut out, v, query_allowed);
        }
    }
    let mut fs: Vec<_> = e.filters.iter().collect();
    fs.sort_by(|a, b| (a.key(), &a.value).cmp(&(b.key(), &b.value)));
    for f in fs {
        let mut value = f.value.clone();
        if form == Form::Brief {
            if rules.filter_default(e.type_, &e.driver, f.key()).is_some_and(|d| d.as_bytes() == value) {
                continue;
            }
            if f.key() == b"is.hash" {
                value = brief_hash(&value);
            }
        }
        sep(&mut out);
        encode_into(&mut out, f.key(), query_allowed);
        out.push('=');
        encode_into(&mut out, &value, query_allowed);
    }
    out
}

pub fn render_anchor(a: &Anchor) -> String {
    let mut s = String::from("unipath://");
    s.push_str(&a.uuid);
    s.push('.');
    s.push_str(&a.host);
    if !a.name.is_empty() {
        s.push('/');
        encode_into(&mut s, &a.name, path_allowed);
    }
    s
}

impl Item {
    pub fn render(&self, form: Form, rules: &dyn Rules) -> String {
        match self {
            Item::Element(e) => render_element(e, form, rules),
            Item::Anchor(a) => render_anchor(a),
        }
    }
}

impl Chain {
    /// The single-string form: elements joined with `#`.
    pub fn render(&self, form: Form, rules: &dyn Rules) -> String {
        let mut out = String::new();
        for (i, item) in self.0.iter().enumerate() {
            if i > 0 {
                out.push('#');
            }
            out.push_str(&item.render(form, rules));
        }
        out
    }

    /// The JSON-array representation: one string per element.
    pub fn to_strings(&self, form: Form, rules: &dyn Rules) -> Vec<String> {
        self.0.iter().map(|i| i.render(form, rules)).collect()
    }
}

