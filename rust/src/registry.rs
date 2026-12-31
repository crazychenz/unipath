//! The driver registry as the grammar needs it (README section 7): types, static filter
//! defaults, alternate-key families and native schemes. Standard drivers match the Go tool.

use crate::ElementType;
use alloc::string::String;
use alloc::vec::Vec;

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Driver {
    pub type_: ElementType,
    pub name: String,
    /// A native scheme, written without `type+`.
    pub native: bool,
    /// Static filter defaults (key, value).
    pub defaults: Vec<(String, String)>,
    /// Alternate-key families, primary key first.
    pub families: Vec<Vec<String>>,
    /// `id.*` keys whose values name another entity (PPARSE-DRAFT.md).
    pub references: Vec<String>,
}

impl Driver {
    pub fn new(type_: ElementType, name: &str) -> Self {
        Self { type_, name: name.into(), native: false, defaults: Vec::new(), families: Vec::new(), references: Vec::new() }
    }

    pub fn native(name: &str) -> Self {
        Self { native: true, ..Self::new(ElementType::Ns, name) }
    }

    pub fn family(mut self, keys: &[&str]) -> Self {
        self.families.push(keys.iter().map(|k| String::from(*k)).collect());
        self
    }

    pub fn filter(mut self, key: &str, default: &str) -> Self {
        self.defaults.push((key.into(), default.into()));
        self
    }

    pub fn reference(mut self, key: &str) -> Self {
        self.references.push(key.into());
        self
    }

    pub fn default(&self, key: &[u8]) -> Option<&str> {
        self.defaults.iter().find(|(k, _)| k.as_bytes() == key).map(|(_, v)| v.as_str())
    }

    /// The primary key of the family `key` (without `id.`) belongs to.
    pub fn primary_key(&self, key: &str) -> Option<&str> {
        self.families.iter().find(|f| f.iter().any(|k| k == key)).map(|f| f[0].as_str())
    }
}

/// What the renderer asks the registry.
pub trait Rules {
    /// May `type+` be dropped in brief form?
    fn single_output(&self, type_: ElementType, driver: &str) -> bool;
    /// A filter's static default for the driver.
    fn filter_default(&self, type_: ElementType, driver: &str, key: &[u8]) -> Option<&str>;
}

#[derive(Clone, Debug, Default)]
pub struct Registry {
    drivers: Vec<Driver>,
    inputs: Vec<Vec<ElementType>>,
}

impl Registry {
    /// A registry that knows nothing: brief form keeps `type+`, no defaults.
    pub fn empty() -> Self {
        Self::default()
    }

    /// The standard drivers.
    pub fn standard() -> Self {
        use ElementType::*;
        let mut r = Self::empty();
        for n in ["nvme", "sata", "scsi", "usb", "virtio", "mmc", "dvdrom", "disk"] {
            r.register(Driver::new(Dev, n));
        }
        let block = &[Dev, Dat];
        r.register_with_inputs(Driver::new(Dev, "loop"), &[Dat]);
        r.register_with_inputs(Driver::new(Dev, "gpt").family(&["guid", "index"]), block);
        r.register_with_inputs(Driver::new(Dev, "mbr").family(&["index"]), block);
        r.register_with_inputs(Driver::new(Dev, "luks").family(&["uuid"]), block);
        r.register_with_inputs(Driver::new(Dev, "lvm").family(&["uuid", "name"]), block);
        r.register_with_inputs(Driver::new(Dev, "md").family(&["uuid"]), block);
        for n in [
            "ext2", "ext3", "ext4", "xfs", "btrfs", "f2fs", "vfat", "exfat", "iso9660", "udf", "squashfs",
            "hfsplus", "jfs", "reiserfs", "bcachefs", "erofs", "refs", "ntfs",
        ] {
            r.register_with_inputs(Driver::new(Ns, n), block);
        }
        // Stands for a step that the program that made the chain could not name (README section 2).
        r.register_with_inputs(Driver::new(Dev, "unknown"), block);
        // An archive may have a name twice: the last one is the default, as with a plain GNU tar extract.
        for n in ["zip", "tar"] {
            r.register_with_inputs(Driver::new(Ns, n).filter("id.occurrence", "last"), block);
        }
        r.register_with_inputs(Driver::new(Dat, "gzip"), &[Dat]);
        // pparse selectors (PPARSE-DRAFT.md): byte ranges, parse-tree nodes, named format parts.
        r.register_with_inputs(Driver::new(Dat, "slice"), &[Dat]);
        r.register_with_inputs(Driver::new(Ns, "pparse"), &[Dat]);
        for n in ["safetensors", "gguf", "hdf5", "elf"] {
            r.register_with_inputs(Driver::new(Ns, n), &[Dat]);
        }
        r.register_with_inputs(Driver::new(Ns, "safetensors-index").reference("id.shard"), &[Dat]);
        for n in ["smb", "nfs", "s3", "https", "ftp", "file"] {
            r.register(Driver::native(n));
        }
        r
    }

    /// Add a driver, replacing one with the same type and name.
    /// Updates to an existing driver preserve its input rules.
    pub fn register(&mut self, driver: Driver) {
        if let Some(index) = self.position(driver.type_, &driver.name) {
            self.drivers[index] = driver;
        } else {
            self.drivers.push(driver);
            self.inputs.push(Vec::new());
        }
    }

    /// Register a driver and specify its allowed input types. A root accepts none.
    pub fn register_with_inputs(&mut self, driver: Driver, inputs: &[ElementType]) {
        let index = self.position(driver.type_, &driver.name).unwrap_or(self.drivers.len());
        self.register(driver);
        self.inputs[index] = inputs.to_vec();
    }

    pub(crate) fn inputs(&self, type_: ElementType, name: &str) -> Option<&[ElementType]> {
        self.position(type_, name).map(|index| self.inputs[index].as_slice())
    }

    fn position(&self, type_: ElementType, name: &str) -> Option<usize> {
        self.drivers.iter().position(|driver| driver.type_ == type_ && driver.name == name)
    }

    pub fn lookup(&self, type_: ElementType, name: &str) -> Option<&Driver> {
        self.drivers.iter().find(|d| d.type_ == type_ && d.name == name)
    }

    /// Every driver with this name, whatever its type (to read brief form).
    pub fn find_by_name(&self, name: &str) -> Vec<&Driver> {
        let mut v: Vec<&Driver> = self.drivers.iter().filter(|d| d.name == name).collect();
        v.sort_by_key(|d| d.type_);
        v
    }
}

impl Rules for Registry {
    fn single_output(&self, type_: ElementType, driver: &str) -> bool {
        self.lookup(type_, driver).is_some()
    }

    fn filter_default(&self, type_: ElementType, driver: &str, key: &[u8]) -> Option<&str> {
        self.lookup(type_, driver)?.default(key)
    }
}

impl crate::Chain {
    /// Write every defaulted selecting filter that isn't there (README section 4), sorted into the others.
    pub fn canonicalize(&self, registry: &Registry) -> Self {
        let mut out = self.clone();
        for item in &mut out.0 {
            let crate::Item::Element(e) = item else { continue };
            let Some(driver) = registry.lookup(e.type_, &e.driver) else { continue };
            for (key, value) in driver.defaults.iter().filter(|(k, _)| k.starts_with("id.")) {
                if !e.filters.iter().any(|f| f.key() == key.as_bytes()) {
                    e.filters.extend(crate::Filter::new(key.as_bytes(), value.as_bytes()));
                }
            }
            e.filters.sort_by(|a, b| (a.key(), &a.value).cmp(&(b.key(), &b.value)));
        }
        out
    }
}
