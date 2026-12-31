use alloc::string::String;
use alloc::vec::Vec;

/// The closed set of annotation prefixes (README section 3).
pub const RESERVED_PREFIXES: [&[u8]; 4] = [b"id.", b"is.", b"hint.", b"cred."];

pub fn is_reserved(key: &[u8]) -> bool {
    RESERVED_PREFIXES.iter().any(|p| key.starts_with(p))
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, PartialOrd, Ord)]
pub enum ElementType {
    /// A physical or virtual device.
    Dev,
    /// A byte stream.
    Dat,
    /// A namespace mapping keys to data.
    Ns,
}

impl ElementType {
    pub fn name(self) -> &'static str {
        match self {
            Self::Dev => "dev",
            Self::Dat => "dat",
            Self::Ns => "ns",
        }
    }

    pub fn from_name(s: &str) -> Option<Self> {
        match s {
            "dev" => Some(Self::Dev),
            "dat" => Some(Self::Dat),
            "ns" => Some(Self::Ns),
            _ => None,
        }
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Form {
    Canonical,
    Brief,
}

/// A native query key. A `None` value is a bare key, written without `=`.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Param {
    pub key: Vec<u8>,
    pub value: Option<Vec<u8>>,
}

/// An annotation: a query key with a reserved prefix and something after it.
#[derive(Clone, Debug)]
pub struct Filter {
    key: Vec<u8>,
    pub value: Vec<u8>,
    source: Option<&'static str>,
}

impl Filter {
    /// `None` unless `key` starts with a reserved prefix and names something after it.
    pub fn new(key: &[u8], value: &[u8]) -> Option<Self> {
        let ok = RESERVED_PREFIXES.iter().any(|p| key.starts_with(p) && key.len() > p.len());
        ok.then(|| Self { key: key.to_vec(), value: value.to_vec(), source: None })
    }

    /// Report where a resolver read this fact. Provenance is not part of path identity.
    pub fn source(&self) -> Option<&'static str> {
        self.source
    }

    pub fn with_source(mut self, source: &'static str) -> Self {
        self.source = Some(source);
        self
    }

    pub fn key(&self) -> &[u8] {
        &self.key
    }
}

impl PartialEq for Filter {
    fn eq(&self, other: &Self) -> bool {
        self.key == other.key && self.value == other.value
    }
}

impl Eq for Filter {}

/// One encapsulation: a driver, a locator and annotations.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Element {
    pub type_: ElementType,
    /// Empty for the bare `dat:` pass-through; the scheme for native elements.
    pub driver: String,
    /// A native scheme is written under its own name, with no `type+`.
    pub native: bool,
    pub authority: Vec<u8>,
    /// The name after the first `/`, decoded. `etc/passwd` and `/etc/passwd` differ.
    pub name: Vec<u8>,
    /// Locator keys, original order, never sorted.
    pub native_keys: Vec<Param>,
    /// `id.` `is.` `hint.` `cred.` keys, in the order given (rendering sorts them).
    pub filters: Vec<Filter>,
}

impl Element {
    pub fn new(type_: ElementType, driver: &str) -> Self {
        Self {
            type_,
            driver: driver.into(),
            native: false,
            authority: Vec::new(),
            name: Vec::new(),
            native_keys: Vec::new(),
            filters: Vec::new(),
        }
    }

    /// The value of the first filter with this key.
    pub fn filter(&self, key: &[u8]) -> Option<&[u8]> {
        self.filters.iter().find(|f| f.key == key).map(|f| f.value.as_slice())
    }
}

/// `unipath://<uuid>.<index-host>[/path]`: a reference to an entity in the index.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Anchor {
    pub uuid: String,
    pub host: String,
    pub name: Vec<u8>,
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub enum Item {
    Element(Element),
    Anchor(Anchor),
}

/// An ordered sequence of items, root first.
#[derive(Clone, Debug, PartialEq, Eq, Default)]
pub struct Chain(pub Vec<Item>);

impl Chain {
    pub fn items(&self) -> &[Item] {
        &self.0
    }
}
