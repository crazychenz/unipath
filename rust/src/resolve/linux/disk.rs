use std::io::{self, Read, Seek, SeekFrom};
use std::string::String;
use std::{format, vec};

pub(super) enum Table {
    Gpt(Option<String>),
    Mbr(u32),
}

struct Header {
    alternate: u64,
    entries: u64,
    count: usize,
    width: usize,
    checksum: u32,
}

fn u32_at(bytes: &[u8], offset: usize) -> u32 {
    u32::from_le_bytes(bytes[offset..offset + 4].try_into().unwrap())
}

fn u64_at(bytes: &[u8], offset: usize) -> u64 {
    u64::from_le_bytes(bytes[offset..offset + 8].try_into().unwrap())
}

fn invalid(message: &'static str) -> io::Error {
    io::Error::new(io::ErrorKind::InvalidData, message)
}

fn read_lba(
    disk: &mut (impl Read + Seek),
    lba: u64,
    sector: u64,
    buffer: &mut [u8],
) -> io::Result<()> {
    let offset = lba
        .checked_mul(sector)
        .ok_or_else(|| invalid("LBA outside the address space"))?;
    disk.seek(SeekFrom::Start(offset))?;
    disk.read_exact(buffer)
}

fn header(disk: &mut (impl Read + Seek), lba: u64, sector: u64) -> io::Result<Option<Header>> {
    let mut bytes = vec![0; sector as usize];
    read_lba(disk, lba, sector, &mut bytes)?;
    if &bytes[..8] != b"EFI PART" {
        return Ok(None);
    }
    let length = u32_at(&bytes, 12) as usize;
    if !(92..=bytes.len()).contains(&length) {
        return Err(invalid("bad GPT header size"));
    }
    let checksum = u32_at(&bytes, 16);
    bytes[16..20].fill(0);
    if crc32fast::hash(&bytes[..length]) != checksum {
        return Err(invalid("GPT header CRC mismatch"));
    }
    let count = u32_at(&bytes, 80) as usize;
    let width = u32_at(&bytes, 84) as usize;
    if !(128..=16 << 20).contains(&width)
        || width % 8 != 0
        || count.checked_mul(width).is_none_or(|size| size > 16 << 20)
    {
        return Err(invalid("invalid GPT entry array size"));
    }
    Ok(Some(Header {
        alternate: u64_at(&bytes, 32),
        entries: u64_at(&bytes, 72),
        count,
        width,
        checksum: u32_at(&bytes, 88),
    }))
}

fn guid(bytes: &[u8]) -> String {
    format!(
        "{:08x}-{:04x}-{:04x}-{:04x}-{:012x}",
        u32_at(bytes, 0),
        u16::from_le_bytes(bytes[4..6].try_into().unwrap()),
        u16::from_le_bytes(bytes[6..8].try_into().unwrap()),
        u16::from_be_bytes(bytes[8..10].try_into().unwrap()),
        u64::from_be_bytes([
            0, 0, bytes[10], bytes[11], bytes[12], bytes[13], bytes[14], bytes[15]
        ]),
    )
}

fn partition(
    disk: &mut (impl Read + Seek),
    header: &Header,
    sector: u64,
    start: u64,
    index: usize,
) -> io::Result<Table> {
    let mut entries = vec![0; header.count * header.width];
    read_lba(disk, header.entries, sector, &mut entries)?;
    if crc32fast::hash(&entries) != header.checksum {
        return Err(invalid("GPT entry array CRC mismatch"));
    }
    let mut fallback = None;
    for (position, entry) in entries.chunks_exact(header.width).enumerate() {
        if entry[..16].iter().all(|&b| b == 0) {
            continue;
        }
        if u64_at(entry, 32) == start {
            return Ok(Table::Gpt(Some(guid(&entry[16..32]))));
        }
        if position + 1 == index {
            fallback = Some(guid(&entry[16..32]));
        }
    }
    Ok(Table::Gpt(fallback))
}

pub(super) fn read(
    disk: &mut (impl Read + Seek),
    sector: u64,
    disk_bytes: u64,
    start: u64,
    index: usize,
) -> io::Result<(Table, bool)> {
    if !(512..=65536).contains(&sector) || !sector.is_power_of_two() {
        return Err(invalid("invalid logical sector size"));
    }
    let primary = header(disk, 1, sector);
    let mut damaged = false;
    let alternate = match primary {
        Ok(Some(header)) => {
            if let Ok(table) = partition(disk, &header, sector, start, index) {
                return Ok((table, false));
            }
            damaged = true;
            Some(header.alternate)
        }
        Ok(None) => None,
        Err(_) => {
            damaged = true;
            (disk_bytes / sector).checked_sub(1)
        }
    };
    if let Some(alternate) = alternate {
        if let Ok(Some(header)) = header(disk, alternate, sector) {
            if let Ok(table) = partition(disk, &header, sector, start, index) {
                return Ok((table, false));
            }
        }
    }
    let mut first = [0; 512];
    read_lba(disk, 0, sector, &mut first)?;
    if first[510..] != [0x55, 0xaa] {
        return Err(invalid("no MBR boot signature"));
    }
    Ok((Table::Mbr(u32_at(&first, 440)), damaged))
}
