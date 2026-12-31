//! Typed constructors for byte-preserving Unipath elements.

use crate::{Anchor, Element, ElementType, Param};
use alloc::vec::Vec;

fn name(path: &[u8]) -> Vec<u8> {
    path.strip_prefix(b"/").unwrap_or(path).to_vec()
}

pub fn dev(driver: &str) -> Element {
    Element::new(ElementType::Dev, driver)
}

pub fn ns(driver: &str, path: &[u8]) -> Element {
    let mut element = Element::new(ElementType::Ns, driver);
    element.name = name(path);
    element
}

pub fn dat(driver: Option<&str>) -> Element {
    Element::new(ElementType::Dat, driver.unwrap_or_default())
}

pub fn native(
    kind: ElementType,
    scheme: &str,
    authority: &[u8],
    path: &[u8],
    keys: Vec<Param>,
) -> Element {
    let mut element = Element::new(kind, scheme);
    element.native = true;
    element.authority = authority.to_vec();
    element.name = name(path);
    element.native_keys = keys;
    element
}

pub fn anchor(uuid: &str, host: &str, path: &[u8]) -> Anchor {
    Anchor {
        uuid: uuid.into(),
        host: host.into(),
        name: name(path),
    }
}
