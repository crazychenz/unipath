use std::ffi::OsString;
use std::fs::File;
use std::io;
use std::os::windows::ffi::{OsStrExt, OsStringExt};
use std::os::windows::io::{AsRawHandle, FromRawHandle};
use std::path::{Path, PathBuf};
use std::ptr::{null, null_mut};
use std::string::String;
use std::vec::Vec;
use std::{format, vec};

use windows_sys::Win32::Foundation::{
    ERROR_INSUFFICIENT_BUFFER, ERROR_MORE_DATA, INVALID_HANDLE_VALUE,
};
use windows_sys::Win32::Storage::FileSystem::{
    BY_HANDLE_FILE_INFORMATION, CreateFileW, FILE_ATTRIBUTE_DIRECTORY,
    FILE_ATTRIBUTE_REPARSE_POINT, FILE_FLAG_BACKUP_SEMANTICS, FILE_FLAG_OPEN_REPARSE_POINT,
    FILE_SHARE_DELETE, FILE_SHARE_READ, FILE_SHARE_WRITE, GetDriveTypeW,
    GetFileInformationByHandle, GetFinalPathNameByHandleW, GetVolumeInformationW,
    GetVolumeNameForVolumeMountPointW, GetVolumePathNameW, OPEN_EXISTING,
};
use windows_sys::Win32::System::IO::DeviceIoControl;

use super::{Kind, Options, Resolution, annotate, finish};
use crate::{Element, ElementType};

fn wide(path: &Path) -> io::Result<Vec<u16>> {
    let mut units: Vec<_> = path.as_os_str().encode_wide().collect();
    if units.contains(&0) {
        return Err(io::Error::new(
            io::ErrorKind::InvalidInput,
            "path contains NUL",
        ));
    }
    units.push(0);
    Ok(units)
}

fn open(path: &Path, flags: u32) -> io::Result<File> {
    let path = wide(path)?;
    // The buffer is NUL-terminated; File owns the resulting handle.
    let handle = unsafe {
        CreateFileW(
            path.as_ptr(),
            0,
            FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE,
            null(),
            OPEN_EXISTING,
            flags,
            null_mut(),
        )
    };
    if handle == INVALID_HANDLE_VALUE {
        return Err(io::Error::last_os_error());
    }
    Ok(unsafe { File::from_raw_handle(handle) })
}

fn information(file: &File) -> io::Result<BY_HANDLE_FILE_INFORMATION> {
    let mut facts = BY_HANDLE_FILE_INFORMATION::default();
    if unsafe { GetFileInformationByHandle(file.as_raw_handle(), &mut facts) } == 0 {
        return Err(io::Error::last_os_error());
    }
    Ok(facts)
}

fn index(facts: &BY_HANDLE_FILE_INFORMATION) -> u64 {
    (u64::from(facts.nFileIndexHigh) << 32) | u64::from(facts.nFileIndexLow)
}

pub(super) fn identity(file: &File) -> io::Result<(u32, u64)> {
    let facts = information(file)?;
    Ok((facts.dwVolumeSerialNumber, index(&facts)))
}

fn without_nul(wide: &[u16]) -> &[u16] {
    wide.split(|&unit| unit == 0).next().unwrap_or_default()
}

fn encode(units: &[u16]) -> Vec<u8> {
    let mut bytes = Vec::new();
    for decoded in std::char::decode_utf16(units.iter().copied()) {
        match decoded {
            Ok(character) => bytes.extend_from_slice(character.encode_utf8(&mut [0; 4]).as_bytes()),
            Err(error) => {
                let unit = error.unpaired_surrogate();
                bytes.extend_from_slice(&[
                    (0xe0 | (unit >> 12)) as u8,
                    (0x80 | ((unit >> 6) & 63)) as u8,
                    (0x80 | (unit & 63)) as u8,
                ]);
            }
        }
    }
    bytes
}

const BACKSLASH: u16 = b'\\' as u16;
const DEVICE: &[u16] = &[BACKSLASH, BACKSLASH, b'?' as u16, BACKSLASH];

fn unit_equal(a: u16, b: u16) -> bool {
    a == b || (a <= 127 && b <= 127 && (a as u8).eq_ignore_ascii_case(&(b as u8)))
}

fn has_prefix(units: &[u16], prefix: &[u16]) -> bool {
    units
        .get(..prefix.len())
        .is_some_and(|start| start.iter().zip(prefix).all(|(&a, &b)| unit_equal(a, b)))
}

fn unc(final_path: &[u16]) -> Option<Element> {
    const EXTENDED: &[u16] = &[
        BACKSLASH,
        BACKSLASH,
        b'?' as u16,
        BACKSLASH,
        b'U' as u16,
        b'N' as u16,
        b'C' as u16,
        BACKSLASH,
    ];
    let path = if has_prefix(final_path, EXTENDED) {
        &final_path[EXTENDED.len()..]
    } else if !final_path.starts_with(DEVICE) {
        final_path.strip_prefix(&[BACKSLASH, BACKSLASH])?
    } else {
        return None;
    };
    let host_end = path.iter().position(|&unit| unit == BACKSLASH)?;
    if host_end == 0 || host_end + 1 == path.len() {
        return None;
    }
    let mut element = Element::new(ElementType::Ns, "smb");
    element.native = true;
    element.authority = encode(&path[..host_end]).to_ascii_lowercase();
    element.name = slash(&path[host_end + 1..]);
    Some(element)
}

fn slash(units: &[u16]) -> Vec<u8> {
    encode(units)
        .into_iter()
        .map(|b| if b == b'\\' { b'/' } else { b })
        .collect()
}

pub(super) fn resolve(path: &Path, options: &Options) -> io::Result<Resolution> {
    let absolute = std::path::absolute(path)?;
    let mut flags = FILE_FLAG_BACKUP_SEMANTICS;
    if options.no_follow {
        flags |= FILE_FLAG_OPEN_REPARSE_POINT;
    }
    let file = open(&absolute, flags)?;
    let facts = information(&file)?;
    let metadata = file.metadata()?;
    let mut final_path = vec![0; 32768];
    let count = unsafe {
        GetFinalPathNameByHandleW(
            file.as_raw_handle(),
            final_path.as_mut_ptr(),
            final_path.len() as u32,
            0,
        )
    } as usize;
    if count == 0 || count >= final_path.len() {
        return Err(io::Error::last_os_error());
    }
    final_path.truncate(count);
    let real = PathBuf::from(OsString::from_wide(&final_path));
    let mut result = Resolution::new(real, &metadata);
    result.kind = if facts.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY != 0 {
        Kind::Directory
    } else if options.no_follow && facts.dwFileAttributes & FILE_ATTRIBUTE_REPARSE_POINT != 0 {
        Kind::Other
    } else {
        Kind::File
    };
    if let Some(namespace) = unc(&final_path) {
        result.push(namespace);
    } else {
        final_path.push(0);
        let mut mount = vec![0; 32768];
        if unsafe {
            GetVolumePathNameW(final_path.as_ptr(), mount.as_mut_ptr(), mount.len() as u32)
        } == 0
        {
            return Err(io::Error::last_os_error());
        }
        let mut fs = [0u16; 261];
        let mut label = [0u16; 261];
        if unsafe {
            GetVolumeInformationW(
                mount.as_ptr(),
                label.as_mut_ptr(),
                label.len() as u32,
                null_mut(),
                null_mut(),
                null_mut(),
                fs.as_mut_ptr(),
                fs.len() as u32,
            )
        } == 0
        {
            result.warn(format!(
                "GetVolumeInformation: {}",
                io::Error::last_os_error()
            ));
        }
        let fs = String::from_utf16_lossy(without_nul(&fs));
        let driver = match fs.to_ascii_uppercase().as_str() {
            "FAT" | "FAT32" => "vfat".into(),
            "CDFS" => "iso9660".into(),
            "NTFS" | "REFS" | "EXFAT" | "UDF" => fs.to_ascii_lowercase(),
            _ => {
                result.warn(format!("file system \"{fs}\" is not in the registry"));
                if fs.is_empty() {
                    "unknown".into()
                } else {
                    fs.chars()
                        .map(|c| {
                            if c.is_ascii_alphanumeric() || matches!(c, '-' | '.') {
                                c.to_ascii_lowercase()
                            } else {
                                '-'
                            }
                        })
                        .collect()
                }
            }
        };
        match unsafe { GetDriveTypeW(mount.as_ptr()) } {
            5 => {
                let mut disk = Element::new(ElementType::Dev, "dvdrom");
                let label = without_nul(&label);
                if !label.is_empty() {
                    annotate(&mut disk, b"hint.volume_id", encode(label), "volume");
                }
                result.push(disk);
            }
            4 => {
                result.warn("remote drive is not a UNC path unipath understands");
                result.partial = true;
            }
            _ => {
                if let Err(error) = disk(&mount, &mut result) {
                    result.warn(format!("cannot query the disk: {error}"));
                    result.partial = true;
                }
            }
        }
        let full = without_nul(&final_path);
        let full = full.strip_prefix(DEVICE).unwrap_or(full);
        let mount = without_nul(&mount);
        let mount = mount.strip_prefix(DEVICE).unwrap_or(mount);
        let name = if has_prefix(full, mount) {
            &full[mount.len()..]
        } else if full.get(1) == Some(&(b':' as u16)) {
            &full[2..]
        } else {
            full
        };
        let first = name
            .iter()
            .position(|&unit| unit != BACKSLASH)
            .unwrap_or(name.len());
        let mut namespace = Element::new(ElementType::Ns, &driver);
        namespace.name = slash(&name[first..]);
        result.push(namespace);
    }
    finish(
        &mut result,
        &metadata,
        Some(index(&facts)),
        options,
        Some(&file),
    );
    Ok(result)
}

fn ioctl(file: &File, code: u32, input: &[u8], size: usize) -> io::Result<Vec<u8>> {
    let mut out = vec![0; size];
    let mut count = 0;
    // Both buffers are valid for the declared lengths and the call is synchronous.
    if unsafe {
        DeviceIoControl(
            file.as_raw_handle(),
            code,
            input.as_ptr().cast(),
            input.len() as u32,
            out.as_mut_ptr().cast(),
            size as u32,
            &mut count,
            null_mut(),
        )
    } == 0
    {
        return Err(io::Error::last_os_error());
    }
    out.truncate(count as usize);
    Ok(out)
}

fn u32_at(bytes: &[u8], offset: usize) -> u32 {
    u32::from_le_bytes(bytes[offset..offset + 4].try_into().unwrap())
}

fn disk(mount: &[u16], result: &mut Resolution) -> io::Result<()> {
    let mut volume = [0u16; 1024];
    if unsafe {
        GetVolumeNameForVolumeMountPointW(mount.as_ptr(), volume.as_mut_ptr(), volume.len() as u32)
    } == 0
    {
        return Err(io::Error::last_os_error());
    }
    let volume = without_nul(&volume);
    let volume = volume.strip_suffix(&[BACKSLASH]).unwrap_or(volume);
    let handle = open(Path::new(&OsString::from_wide(volume)), 0)?;
    let extents = ioctl(&handle, 0x00560000, &[], 4096)?;
    if extents.len() < 32 || u32_at(&extents, 0) == 0 {
        return Err(io::Error::other("short disk extents response"));
    }
    let count = u32_at(&extents, 0);
    let drive = format!(r"\\.\PhysicalDrive{}", u32_at(&extents, 8));
    let handle = open(Path::new(&drive), 0)?;
    let descriptor = ioctl(&handle, 0x002d1400, &[0; 12], 4096).unwrap_or_default();
    let bus = if descriptor.len() >= 32 {
        u32_at(&descriptor, 28)
    } else {
        0
    };
    let driver = match bus {
        1 | 10 => "scsi",
        2 | 3 | 11 => "sata",
        7 => "usb",
        12 | 13 => "mmc",
        17 => "nvme",
        _ => {
            result.warn(format!(
                "storage bus type 0x{bus:x} is unknown, using the generic driver \"disk\""
            ));
            "disk"
        }
    };
    let mut physical = Element::new(ElementType::Dev, driver);
    if descriptor.len() >= 32 {
        for (offset, key) in [(16, b"hint.model".as_slice()), (24, b"hint.serial")] {
            let offset = u32_at(&descriptor, offset) as usize;
            if offset > 0 {
                if let Some(value) = descriptor.get(offset..) {
                    let value = value
                        .split(|&byte| byte == 0)
                        .next()
                        .unwrap_or_default()
                        .trim_ascii();
                    if !value.is_empty() {
                        annotate(&mut physical, key, value, "ioctl");
                    }
                }
            }
        }
    }
    result.push(physical);
    for size in [1 << 16, 1 << 18, 1 << 20, 1 << 22] {
        let layout = match ioctl(&handle, 0x00070050, &[], size) {
            Ok(layout) => layout,
            Err(error)
                if error.raw_os_error().is_some_and(|code| {
                    code as u32 == ERROR_INSUFFICIENT_BUFFER || code as u32 == ERROR_MORE_DATA
                }) =>
            {
                continue;
            }
            Err(_) => break,
        };
        if layout.len() < 48 {
            break;
        }
        let style = u32_at(&layout, 0);
        let partitions = u32_at(&layout, 4) as usize;
        let entry = layout[48..]
            .chunks_exact(144)
            .take(partitions)
            .find(|entry| entry[8..16] == extents[16..24]);
        if let Some(entry) = entry {
            match style {
                0 | 1 => {
                    let mut element =
                        Element::new(ElementType::Dev, if style == 0 { "mbr" } else { "gpt" });
                    annotate(
                        &mut element,
                        b"id.index",
                        format!("{}", u32_at(entry, 24)),
                        "ioctl",
                    );
                    if style == 0 {
                        annotate(
                            &mut element,
                            b"hint.signature",
                            format!("{:08x}", u32_at(&layout, 8)),
                            "ioctl",
                        );
                    } else {
                        let id = &entry[48..64];
                        let guid = format!(
                            "{:08x}-{:04x}-{:04x}-{:04x}-{:012x}",
                            u32_at(id, 0),
                            u16::from_le_bytes(id[4..6].try_into().unwrap()),
                            u16::from_le_bytes(id[6..8].try_into().unwrap()),
                            u16::from_be_bytes(id[8..10].try_into().unwrap()),
                            u64::from_be_bytes([
                                0, 0, id[10], id[11], id[12], id[13], id[14], id[15]
                            ])
                        );
                        annotate(&mut element, b"id.guid", guid, "ioctl");
                    }
                    result.push(element);
                }
                _ => {
                    result.warn(format!("partition style {style} is not supported"));
                    result.partial = true;
                }
            }
        }
        break;
    }
    if count > 1 {
        result.warn(format!(
            "volume spans {count} disk extents; the chain follows only the first"
        ));
        result.partial = true;
    }
    if result.partial {
        result.push(Element::new(ElementType::Dev, "unknown"));
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn windows_paths_keep_streams_and_non_unicode_names() {
        let path: Vec<_> = r"\\?\UNC\HOST\share\file:stream".encode_utf16().collect();
        let element = unc(&path).unwrap();
        assert_eq!(element.authority, b"host");
        assert_eq!(element.name, b"share/file:stream");
        assert_eq!(slash(&[b'a' as u16, BACKSLASH, 0xd800]), b"a/\xed\xa0\x80");
    }
}
