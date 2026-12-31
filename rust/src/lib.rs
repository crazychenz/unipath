//! Unipath: the universal path grammar (README sections 1 to 5), `no_std` + `alloc`.
//!
//! Parses and formats chains of elements in canonical and brief form. Decoded names,
//! authorities, keys and values are raw bytes: a path is percent-encoded bytes and need
//! not be UTF-8. Errors are plain codes (no `core::fmt`), formatted by the caller.
//! Identity (UUIDv5) is a separate module's job.
#![no_std]
#![deny(unsafe_code)]

extern crate alloc;
#[cfg(feature = "resolve")]
extern crate std;

pub mod build;
pub mod encode;
pub mod hash;
mod model;
mod parse;
mod registry;
mod render;
pub mod selectors;
pub mod validate;
#[cfg(feature = "resolve")]
pub mod resolve;

pub use model::{Anchor, Chain, Element, ElementType, Filter, Form, Item, Param, RESERVED_PREFIXES, is_reserved};
#[cfg(feature = "json")]
pub use parse::{JsonError, parse_json};
pub use parse::{ErrorKind, ParseError, parse_chain, parse_element, parse_elements};
pub use registry::{Driver, Registry, Rules};
pub use render::{render_anchor, render_element, scheme};
