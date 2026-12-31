use std::collections::BTreeMap;
use std::fs;
use std::io;
use std::os::unix::ffi::OsStringExt;
use std::os::unix::fs::FileTypeExt;
use std::path::{Path, PathBuf};
use std::string::{String, ToString};
use std::vec::Vec;
use std::{format, vec};

use super::{Device, Options, Resolution, annotate, clean, dev_number, disk, host, read_bounded};
use crate::resolve::open_read;
use crate::{Element, ElementType, Item};

type Chain = (Vec<Element>, bool);

fn read(root: &Path, path: &Path) -> Vec<u8> {
    read_bounded(&host(root, path), 1 << 20).unwrap_or_default()
}

pub(super) fn udev(root: &Path, device: Device) -> BTreeMap<String, String> {
    let path = format!("/run/udev/data/b{}:{}", device.0, device.1);
    let bytes = read(root, Path::new(&path));
    String::from_utf8_lossy(&bytes)
        .lines()
        .filter_map(|line| {
            let (key, value) = line.strip_prefix("E:")?.split_once('=')?;
            Some((key.to_string(), value.to_string()))
        })
        .collect()
}

fn dev(driver: &str) -> Element {
    Element::new(ElementType::Dev, driver)
}

fn gap(mut chain: Vec<Element>) -> Chain {
    if chain
        .last()
        .is_some_and(|element| element.driver != "unknown")
    {
        chain.push(dev("unknown"));
    }
    (chain, false)
}

pub(super) struct Walker<'a> {
    pub options: &'a Options,
    pub depth: usize,
    pub result: &'a mut Resolution,
}

impl Walker<'_> {
    fn text(&self, path: &Path, relative: &str) -> String {
        let bytes = read(&self.options.sysroot, &path.join(relative));
        String::from_utf8_lossy(&bytes).trim().to_string()
    }

    fn number(&self, path: &Path) -> Option<Device> {
        dev_number(&read(&self.options.sysroot, &path.join("dev")))
    }

    pub fn walk(&mut self, number: Device, depth: usize) -> Chain {
        if depth > 16 {
            self.result.warn("device stack deeper than 16 layers");
            return (vec![], false);
        }
        let link = Path::new("/sys/dev/block").join(format!("{}:{}", number.0, number.1));
        let Ok(target) = fs::read_link(host(&self.options.sysroot, &link)) else {
            self.result.warn(format!(
                "block device {}:{} not found in sysfs",
                number.0, number.1
            ));
            return (vec![], false);
        };
        let path = clean(&Path::new("/sys/dev/block").join(target));
        let name = path
            .file_name()
            .and_then(|value| value.to_str())
            .unwrap_or_default();
        let properties = udev(&self.options.sysroot, number);
        if host(&self.options.sysroot, &path.join("partition")).exists() {
            let Some(parent) = path.parent() else {
                return (vec![], false);
            };
            let Some(parent_number) = self.number(parent) else {
                self.result
                    .warn(format!("cannot read device number of {}", parent.display()));
                return (vec![], false);
            };
            let (mut chain, complete) = self.walk(parent_number, depth + 1);
            let Some(partition) = self.partition(&path, parent, &properties) else {
                return gap(chain);
            };
            chain.push(partition);
            return (chain, complete);
        }
        if name.starts_with("loop") {
            return self.loop_device(&path, name);
        }
        if name.starts_with("dm-") || name.starts_with("md") {
            return self.virtual_device(&path, name, &properties, depth);
        }
        if ["nbd", "zram", "ram"]
            .iter()
            .any(|prefix| name.starts_with(prefix))
        {
            self.result.warn(format!(
                "{name} is a virtual block device with no backing object unipath can name"
            ));
            return (vec![], false);
        }
        (vec![self.disk(&path, name, &properties)], true)
    }

    fn disk(&mut self, path: &Path, name: &str, properties: &BTreeMap<String, String>) -> Element {
        let has_bus = |prefix| {
            path.iter().filter_map(|part| part.to_str()).any(|part| {
                part.strip_prefix(prefix).is_some_and(|rest| {
                    !rest.is_empty() && rest.bytes().all(|b| b.is_ascii_digit())
                })
            })
        };
        let driver = if name.starts_with("nvme") {
            "nvme"
        } else if name.starts_with("sr") {
            "dvdrom"
        } else if name.starts_with("mmcblk") {
            "mmc"
        } else if name.starts_with("vd") {
            "virtio"
        } else if has_bus("usb") {
            "usb"
        } else if path.to_string_lossy().contains("/virtio") {
            "virtio"
        } else if has_bus("ata") {
            "sata"
        } else if name.starts_with("sd") {
            "scsi"
        } else {
            self.result.warn(format!(
                "transport of {name} is unknown, using the generic driver \"disk\""
            ));
            "disk"
        };
        let mut element = dev(driver);
        if driver == "dvdrom" {
            if let Some(label) = properties.get("ID_FS_LABEL") {
                annotate(&mut element, b"hint.volume_id", label, "udev");
            }
            return element;
        }
        let mut model = self.text(path, "device/model");
        let model_source = if model.is_empty() { "udev" } else { "sysfs" };
        if model.is_empty() {
            model = properties
                .get("ID_MODEL")
                .map(|value| value.replace('_', " "))
                .unwrap_or_default();
        }
        let mut serial = self.text(path, "device/serial");
        if serial.is_empty() {
            serial = self.text(path, "serial");
        }
        let serial_source = if serial.is_empty() { "udev" } else { "sysfs" };
        if serial.is_empty() {
            serial = properties
                .get("ID_SERIAL_SHORT")
                .cloned()
                .unwrap_or_default();
        }
        for (key, value, source) in [
            (b"hint.model".as_slice(), model, model_source),
            (b"hint.serial", serial, serial_source),
        ] {
            if !value.is_empty() {
                annotate(&mut element, key, value, source);
            }
        }
        element
    }

    fn loop_device(&mut self, path: &Path, name: &str) -> Chain {
        let mut backing = read(&self.options.sysroot, &path.join("loop/backing_file"));
        if backing.last() == Some(&b'\n') {
            backing.pop();
        }
        let limit = if self.options.max_depth == 0 {
            8
        } else {
            self.options.max_depth.min(64)
        };
        if backing.is_empty() || backing.ends_with(b" (deleted)") || self.depth >= limit {
            self.result.warn(format!(
                "{name}: missing, deleted or too deeply nested backing file"
            ));
            return (vec![], false);
        }
        let backing = PathBuf::from(std::ffi::OsString::from_vec(backing));
        let mut options = self.options.clone();
        options.no_hash = true;
        match super::resolve(&backing, &options, self.depth + 1) {
            Ok(result) => {
                for mut item in result.diagnostics {
                    item.message = format!("loop backing file: {}", item.message);
                    self.result.diagnostics.push(item);
                }
                let mut chain: Vec<_> = result
                    .chain
                    .0
                    .into_iter()
                    .filter_map(|item| {
                        if let Item::Element(element) = item {
                            Some(element)
                        } else {
                            None
                        }
                    })
                    .collect();
                if chain
                    .last()
                    .is_some_and(|element| element.type_ == ElementType::Dat)
                {
                    chain.pop();
                }
                (chain, !result.partial)
            }
            Err(error) => {
                self.result
                    .warn(format!("loop backing file {}: {error}", backing.display()));
                (vec![], false)
            }
        }
    }

    fn virtual_device(
        &mut self,
        path: &Path,
        name: &str,
        properties: &BTreeMap<String, String>,
        depth: usize,
    ) -> Chain {
        let entries = fs::read_dir(host(&self.options.sysroot, &path.join("slaves")));
        let mut slaves: Vec<_> = entries
            .into_iter()
            .flatten()
            .filter_map(Result::ok)
            .map(|entry| entry.file_name())
            .collect();
        slaves.sort();
        let numbers: Vec<_> = slaves
            .iter()
            .filter_map(|entry| self.number(&path.join("slaves").join(entry)))
            .collect();
        let (mut chain, complete) = if let Some(&first) = numbers.first() {
            let (chain, complete) = self.walk(first, depth + 1);
            let count = numbers.len();
            if count > 1 {
                self.result.warn(format!(
                    "{name} spans {count} underlying devices; the chain follows only the first"
                ));
                gap(chain)
            } else {
                (chain, complete)
            }
        } else {
            self.result
                .warn(format!("{name} has no underlying devices in sysfs"));
            (vec![], false)
        };

        let element = if name.starts_with("md") {
            properties.get("MD_UUID").map(|uuid| {
                let mut element = dev("md");
                annotate(&mut element, b"id.uuid", uuid, "udev");
                element
            })
        } else {
            self.mapper(path)
        };
        if let Some(element) = element {
            chain.push(element);
            (chain, complete)
        } else {
            self.result
                .warn(format!("cannot identify the device layer of {name}"));
            gap(chain)
        }
    }

    fn mapper(&self, path: &Path) -> Option<Element> {
        let uuid = self.text(path, "dm/uuid");
        if uuid.starts_with("CRYPT-LUKS") {
            let hex = uuid.split('-').nth(2)?;
            if hex.len() != 32 || !hex.bytes().all(|b| b.is_ascii_hexdigit()) {
                return None;
            }
            let mut element = dev("luks");
            annotate(
                &mut element,
                b"id.uuid",
                hyphenate(hex, &[8, 4, 4, 4, 12])?.to_ascii_lowercase(),
                "dm",
            );
            return Some(element);
        }
        let lvm = uuid.strip_prefix("LVM-")?.get(32..64)?;
        let mut element = dev("lvm");
        annotate(
            &mut element,
            b"id.uuid",
            hyphenate(lvm, &[6, 4, 4, 4, 4, 4, 6])?,
            "dm",
        );
        let name = self.text(path, "dm/name").replace("--", "\0");
        if let Some((vg, lv)) = name.split_once('-') {
            if !lv.contains('-') {
                annotate(
                    &mut element,
                    b"id.name",
                    format!("{vg}/{lv}").replace('\0', "-"),
                    "dm",
                );
            }
        }
        Some(element)
    }

    fn partition(
        &mut self,
        path: &Path,
        parent: &Path,
        properties: &BTreeMap<String, String>,
    ) -> Option<Element> {
        let index = match self.text(path, "partition").parse::<usize>() {
            Ok(index) => index,
            Err(_) => {
                self.result.warn(format!(
                    "cannot read the partition number of {}",
                    path.display()
                ));
                return None;
            }
        };
        let scheme = properties
            .get("ID_PART_ENTRY_SCHEME")
            .map(String::as_str)
            .unwrap_or_default();
        let guid = properties
            .get("ID_PART_ENTRY_UUID")
            .filter(|guid| !guid.is_empty())
            .map(|guid| guid.to_ascii_lowercase());
        let signature = properties
            .get("ID_PART_TABLE_UUID")
            .and_then(|text| u32::from_str_radix(text, 16).ok());
        let known = match scheme {
            "gpt" => guid.map(|guid| disk::Table::Gpt(Some(guid))),
            "dos" => signature.map(disk::Table::Mbr),
            _ => None,
        };
        let mut source = "udev";
        let table = match known {
            Some(table) => Some(table),
            None => match self.read_partition(path, parent, index) {
                Ok((table, damaged)) => {
                    if damaged {
                        self.result
                            .warn(format!("GPT on {} is damaged", parent.display()));
                    }
                    source = match table {
                        disk::Table::Gpt(_) => "gpt",
                        disk::Table::Mbr(_) => "mbr",
                    };
                    Some(table)
                }
                Err(error) => {
                    self.result.warn(format!(
                        "cannot read the partition table of {}: {error}",
                        parent.display()
                    ));
                    match scheme {
                        "gpt" => Some(disk::Table::Gpt(None)),
                        "dos" => {
                            let mut element = dev("mbr");
                            annotate(&mut element, b"id.index", index.to_string(), "sysfs");
                            return Some(element);
                        }
                        _ => None,
                    }
                }
            },
        };
        let element = match table? {
            disk::Table::Gpt(guid) => {
                let mut element = dev("gpt");
                if let Some(guid) = guid {
                    annotate(&mut element, b"id.guid", guid, source);
                } else {
                    self.result.warn(format!(
                        "partition GUID of {} not available",
                        path.display()
                    ));
                }
                annotate(&mut element, b"id.index", index.to_string(), "sysfs");
                element
            }
            disk::Table::Mbr(signature) => {
                let mut element = dev("mbr");
                annotate(&mut element, b"id.index", index.to_string(), "sysfs");
                annotate(
                    &mut element,
                    b"hint.signature",
                    format!("{signature:08x}"),
                    source,
                );
                element
            }
        };
        Some(element)
    }

    fn read_partition(
        &self,
        path: &Path,
        parent: &Path,
        index: usize,
    ) -> io::Result<(disk::Table, bool)> {
        let name = parent
            .file_name()
            .ok_or_else(|| io::Error::other("missing disk name"))?;
        let disk_path = host(&self.options.sysroot, &Path::new("/dev").join(name));
        let mut file = open_read(&disk_path)?;
        if self.options.sysroot == Path::new("/") && !file.metadata()?.file_type().is_block_device()
        {
            return Err(io::Error::other("disk node is not a block device"));
        }
        let sector = self
            .text(parent, "queue/logical_block_size")
            .parse::<u64>()
            .ok()
            .filter(|sector| *sector >= 512)
            .unwrap_or(512);
        let units = |path, field| {
            self.text(path, field)
                .parse::<u64>()
                .unwrap_or(0)
                .saturating_mul(512)
        };
        disk::read(
            &mut file,
            sector,
            units(parent, "size"),
            units(path, "start") / sector,
            index,
        )
    }
}

fn hyphenate(value: &str, lengths: &[usize]) -> Option<String> {
    let mut result = String::new();
    let mut offset = 0;
    for &length in lengths {
        if offset > 0 {
            result.push('-');
        }
        result.push_str(value.get(offset..offset + length)?);
        offset += length;
    }
    (offset == value.len()).then_some(result)
}
