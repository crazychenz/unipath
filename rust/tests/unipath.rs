mod json;

use unipath::*;

fn std_reg() -> Registry {
    Registry::standard()
}

fn parse1(s: &str) -> Element {
    match parse_element(s, &std_reg(), false).unwrap() {
        Item::Element(e) => e,
        Item::Anchor(_) => panic!("anchor"),
    }
}

const NVME: &str = "dev+nvme:/?hint.model=Samsung%20SSD%20980&hint.serial=S64DNX0T123456\
#dev+gpt:/?id.guid=5e2a9a6c-1f08-4b7d-8c41-0d52aa77f19b&id.index=2\
#ns+ext4:/home/me/a.zip?is.inode=1310725&is.mtime=1764323998\
#ns+zip:/docs/b.txt?id.occurrence=last\
#dat:/?is.hash=md5:::aa,sha256:::bb&is.size=9120";
const S3: &str = "s3://bucket-x/logs/a.gz?id.version=3HL4kqtJlcpXroDTDmJ&is.size=48211\
#dat+gzip:/#ns+tar:/var/log/syslog?id.occurrence=last#dat:/?is.size=9120";
const HTTPS: &str =
    "https://host.example.com/dl?file=a.zip&rev=7&~id.token=abc&is.size=48211#ns+zip:/b.txt?id.occurrence=last";
const ANCHORED: &str = "unipath://7f3a9c1e-4b2d-4c8e-9a51-2d6f0b8e13aa.idx.example.com/data/a.zip#ns+zip:/b.txt";

#[test]
fn readme_examples_round_trip_canonical() {
    let reg = std_reg();
    for text in [
        NVME,
        S3,
        HTTPS,
        ANCHORED,
        "ns+ntfs:/Users/a/doc.txt:Zone.Identifier",
        "ns+btrfs:/@home/me/a.txt",
        "dat+gpg:/?cred.keyid=9F2C4A1E",
        "s3://bucket-x/odd%3Fname.txt",
        "dev+dvdrom:/?hint.disc_id=x&id.session=1#ns+iso9660:/archives/a.zip?is.view=joliet#ns+zip:/b.txt?id.occurrence=last#dat:/?is.hash=crc32:::1a2b3c4d&is.size=9120",
    ] {
        let chain = parse_chain(text, &reg, false).unwrap();
        assert_eq!(chain.render(Form::Canonical, &reg), text);
    }
}

#[test]
fn brief_form_and_json_arrays() {
    let reg = std_reg();
    let chain = parse_chain(NVME, &reg, false).unwrap();
    let brief = chain.render(Form::Brief, &reg);
    assert_eq!(
        brief,
        "nvme:?hint.model=Samsung%20SSD%20980&hint.serial=S64DNX0T123456\
#gpt:?id.guid=5e2a9a6c-1f08-4b7d-8c41-0d52aa77f19b&id.index=2\
#ext4:/home/me/a.zip?is.inode=1310725&is.mtime=1764323998\
#zip:/docs/b.txt\
#dat:?is.hash=md5:aa,sha256:bb&is.size=9120"
    );
    // The default id.occurrence=last is left out, and is all that differs when read again.
    let again = parse_chain(&brief, &reg, true).unwrap();
    assert_eq!(again.render(Form::Canonical, &reg), NVME.replace("?id.occurrence=last", ""));
    assert_eq!(again.canonicalize(&reg), chain);

    let items = ["dvdrom:?id.session=1", "iso9660:/archives/a.zip", "zip:/b.txt"];
    let chain = parse_elements(&items, &reg, true).unwrap();
    assert_eq!(chain.to_strings(Form::Brief, &reg), items);
    // rar is not registered: brief needs ns+rar.
    assert!(parse_elements(&["rar:/b.txt"], &reg, true).is_err());
    assert_eq!(chain.to_strings(Form::Canonical, &Registry::empty())[2], "ns+zip:/b.txt");
}

#[test]
fn name_delimiter() {
    assert_eq!(parse1("ns+tar:/etc/passwd").name, b"etc/passwd");
    assert_eq!(parse1("ns+tar://etc/passwd").name, b"/etc/passwd");
    assert_eq!(parse1("ns+tar:/./etc/passwd").name, b"./etc/passwd");
    assert_eq!(parse1("ns+tar:/").name, b"");
    assert_eq!(parse1("dvdrom:?id.session=1").name, b"");
    assert_eq!(parse1("ns+tar://host/x").authority, b"");
    assert_eq!(parse1("smb://Host/share/f").authority, b"host");
}

#[test]
fn native_keys_and_escapes() {
    let e = parse1("https://h.example.com/dl?file=a.zip&~id.token=abc&~~x=1&bare&is.size=1");
    let p = |k: &str, v: Option<&str>| Param { key: k.into(), value: v.map(|v| v.into()) };
    assert_eq!(e.native_keys, vec![p("file", Some("a.zip")), p("id.token", Some("abc")), p("~x", Some("1")), p("bare", None)]);
    assert_eq!(e.filters, vec![Filter::new(b"is.size", b"1").unwrap()]);
    // Percent normalization: unreserved decoded, hex upper case, raw bytes kept.
    let e = parse1("ns+ext4:/%61%2f%7e%e9?hint.x=%7e");
    assert_eq!(render_element(&e, Form::Canonical, &Registry::empty()), "ns+ext4:/a/~%E9?hint.x=~");
    assert_eq!(parse1("dat:?is.hash=sha256:abcd").filter(b"is.hash"), Some(&b"sha256:::abcd"[..]));
    assert_eq!(parse1("git+ssh://host/repo").driver, "git+ssh");
}

#[test]
fn errors() {
    let reg = std_reg();
    for bad in [
        "", "nothing", "ns+tar:no-slash", "nvme:/?id.index", "ns+tar:/a%zz", "ns+tar:/a%4", "ns+tar:/a?&x",
        "ns+tar:/a?", "bogus:/x", "ns:/x", "dev+:/", "ns+smb://h/s", "nvme:?id.=1", "unipath://nope.example.com/x",
        "unipath://7f3a9c1e-4b2d-4c8e-9a51-2d6f0b8e13aa.bad_host/x",
        "unipath://7F3A9C1E-4B2D-4C8E-9A51-2D6F0B8E13AA.idx.example.com",
        "unipath://7f3a9c1e-4b2d-4c8e-9a51-2d6f0b8e13aa.idx.example.com/x?y",
    ] {
        assert!(parse_chain(bad, &reg, true).is_err(), "{bad}");
    }
    let e = parse_chain("nvme:#ns+tar:/a%zz", &reg, true).unwrap_err();
    assert_eq!((e.kind, e.index), (ErrorKind::BadEscape, Some(1)));
    // Unknown schemes: an error when strict, an opaque native element otherwise.
    assert_eq!(parse_chain("bogus:/x", &reg, true).unwrap_err().kind, ErrorKind::UnknownScheme);
    let Item::Element(e) = parse_element("bogus:/x", &reg, false).unwrap() else { panic!() };
    assert!(e.native);
}

#[test]
fn ambiguous_brief_driver() {
    let mut reg = std_reg();
    reg.register(Driver::new(ElementType::Dat, "twin"));
    reg.register(Driver::new(ElementType::Ns, "twin"));
    assert_eq!(parse_element("twin:/", &reg, true).unwrap_err().kind, ErrorKind::AmbiguousDriver);
    assert!(matches!(parse_element("dat+twin:/", &reg, true), Ok(Item::Element(e)) if e.type_ == ElementType::Dat));
}

fn sorted(mut e: Element) -> Element {
    e.filters.sort_by(|a, b| (a.key(), &a.value).cmp(&(b.key(), &b.value)));
    e
}

/// The shared corpus (testdata/corpus.json): expected strings come from the Go renderer.
#[test]
fn go_parity_corpus() {
    let reg = std_reg();
    let text = std::fs::read_to_string(concat!(env!("CARGO_MANIFEST_DIR"), "/../testdata/corpus.json")).unwrap();
    let rows = json::parse(&text);
    assert!(rows.arr().len() > 400);
    for (n, r) in rows.arr().iter().enumerate() {
        let type_ = ElementType::from_name(r.get("type").str()).unwrap();
        let mut e = Element::new(type_, r.get("driver").str());
        e.native = r.get("native").bool();
        e.authority = r.get("authority").str().into();
        e.name = r.get("name").str().into();
        for kv in r.get("native_keys").arr() {
            let kv = kv.arr();
            e.native_keys.push(Param {
                key: kv[0].str().into(),
                value: (kv[1] != json::J::Null).then(|| kv[1].str().into()),
            });
        }
        for kv in r.get("filters").arr() {
            let kv = kv.arr();
            e.filters.push(Filter::new(kv[0].str().as_bytes(), kv[1].str().as_bytes()).unwrap());
        }
        let (canon, brief) = (r.get("canonical").str(), r.get("brief").str());
        assert_eq!(render_element(&e, Form::Canonical, &reg), canon, "row {n} canonical");
        assert_eq!(render_element(&e, Form::Brief, &reg), brief, "row {n} brief");

        // A native element with no authority and a name starting with '/' prints as
        // "scheme://name", which reads back as an authority (same in the Python library).
        if e.native && e.authority.is_empty() && e.name.starts_with(b"/") {
            continue;
        }
        let want = Item::Element(sorted(e));
        assert_eq!(parse_element(canon, &reg, true).unwrap(), want, "row {n}: {canon}");
        // Brief form leaves defaults out; canonicalize() writes them again.
        let read = |s: &str| Chain(vec![parse_element(s, &reg, true).unwrap()]).canonicalize(&reg);
        assert_eq!(read(brief), read(canon), "row {n}: {brief}");
    }
}

#[test]
fn hash_entries() {
    use unipath::hash::*;
    let e = |a: &str, v: &str, l: Option<u64>, o: Option<u64>| HashEntry { algorithm: a.into(), value: v.into(), length: l, offset: o };
    assert_eq!(
        format_entries(&[e("sha256", "bb", None, None), e("md5", "aa", Some(10), Some(2)), e("md5", "cc", None, None)]).unwrap(),
        "md5:::cc,md5:10:2:aa,sha256:::bb"
    );
    assert!(format_entries(&[e("md5", "a", None, None), e("md5", "b", None, None)]).is_none());
    assert_eq!(brief_hash(b"md5:::aa,md5:10:2:bb"), b"md5:aa,md5:10:2:bb");
    assert_eq!(expand_brief_hash(b"md5:aa,sha256:bb"), b"md5:::aa,sha256:::bb");
}

/// Random chains: render then parse, in both forms, equals the original (as Python's property test).
#[test]
fn round_trip_property() {
    let reg = std_reg();
    let mut x = 0x2026_1218_u64;
    let mut next = move |n: usize| {
        x ^= x << 13;
        x ^= x >> 7;
        x ^= x << 17;
        (x % n as u64) as usize
    };
    let alphabet: Vec<&[u8]> = ["a", "b", "X", "0", " ", "-", ".", "_", "~", ":", "/", "@", "#", "?", "&", "=", "%", "'", "é", "\u{ff}"]
        .iter()
        .map(|s| s.as_bytes())
        .collect();
    let text = |next: &mut dyn FnMut(usize) -> usize| {
        let mut v = Vec::new();
        for _ in 0..next(8) {
            let c = alphabet[next(alphabet.len())];
            if c == b"\xc3\xbf" || c == "\u{ff}".as_bytes() {
                v.push(0xff); // a raw byte that is not UTF-8
            } else {
                v.extend_from_slice(c);
            }
        }
        v
    };
    for _ in 0..500 {
        let mut items = Vec::new();
        for i in 0..next(4) + 1 {
            let mut e = match (i, next(3)) {
                (0, _) => Element::new(ElementType::Dev, ["nvme", "usb", "sata"][next(3)]),
                (_, 0) => Element::new(ElementType::Dev, ["gpt", "lvm", "luks"][next(3)]),
                (_, 1) => {
                    let mut e = Element::new(ElementType::Ns, ["ext4", "xfs", "ntfs", "btrfs"][next(4)]);
                    e.name = text(&mut next);
                    e
                }
                _ => {
                    let mut e = Element::new(ElementType::Ns, "nfs");
                    e.native = true;
                    e.authority = b"host.example.com".to_vec();
                    e.name = [b"x".to_vec(), text(&mut next)].concat();
                    for _ in 0..next(3) {
                        let key = [b"k".to_vec(), text(&mut next)].concat();
                        let value = (next(2) == 0).then(|| text(&mut next));
                        e.native_keys.push(Param { key, value });
                    }
                    e
                }
            };
            let mut fs = Vec::new();
            for _ in 0..next(4) {
                let prefix = ["id_", "is_", "hint_", "cred_"][next(4)];
                let key = format!("{}{}", &prefix.replace('_', "."), ["a", "b", "c_d"][next(3)]);
                fs.push((key, text(&mut next)));
            }
            fs.sort();
            e.filters = fs.iter().map(|(k, v)| Filter::new(k.as_bytes(), v).unwrap()).collect();
            items.push(Item::Element(e));
        }
        let chain = Chain(items);
        for form in [Form::Canonical, Form::Brief] {
            let s = chain.render(form, &reg);
            assert_eq!(parse_chain(&s, &reg, true).unwrap(), chain, "{s}");
        }
    }
}

/// pparse selectors (PPARSE-DRAFT.md): the shared corpus testdata/selectors.json. Canonical and
/// brief strings were written by the Go renderer; validity and references are specified in the file.
#[test]
fn selector_corpus() {
    use unipath::selectors::*;
    let reg = std_reg();
    let text = std::fs::read_to_string(concat!(env!("CARGO_MANIFEST_DIR"), "/../testdata/selectors.json")).unwrap();
    let rows = json::parse(&text);
    assert!(rows.arr().len() > 30);
    for (n, r) in rows.arr().iter().enumerate() {
        let mut e = Element::new(ElementType::from_name(r.get("type").str()).unwrap(), r.get("driver").str());
        e.native = r.get("native").bool();
        e.authority = r.get("authority").str().into();
        e.name = r.get("name").str().into();
        for kv in r.get("native_keys").arr() {
            let kv = kv.arr();
            e.native_keys.push(Param { key: kv[0].str().into(), value: (kv[1] != json::J::Null).then(|| kv[1].str().into()) });
        }
        for kv in r.get("filters").arr() {
            let kv = kv.arr();
            e.filters.push(Filter::new(kv[0].str().as_bytes(), kv[1].str().as_bytes()).unwrap());
        }
        let (canon, brief) = (r.get("canonical").str(), r.get("brief").str());
        assert_eq!(render_element(&e, Form::Canonical, &reg), canon, "row {n}");
        assert_eq!(render_element(&e, Form::Brief, &reg), brief, "row {n}");
        assert_eq!(check_selector(&e).is_none(), r.get("valid").bool(), "row {n}: {canon} {:?}", check_selector(&e));
        let refs: Vec<(String, &str, String)> = references(&e, &reg, false)
            .unwrap_or_else(|| panic!("row {n}: reference does not parse"))
            .iter()
            .map(|x| {
                let kind = match x.kind {
                    ReferenceKind::Absolute(_) => "absolute",
                    ReferenceKind::Relative => "relative",
                };
                (String::from_utf8(x.key.clone()).unwrap(), kind, String::from_utf8(x.value.clone()).unwrap())
            })
            .collect();
        let want: Vec<(String, &str, String)> = r
            .get("refs")
            .arr()
            .iter()
            .map(|x| {
                let x = x.arr();
                (x[0].str().to_string(), if x[1].str() == "absolute" { "absolute" } else { "relative" }, x[2].str().to_string())
            })
            .collect();
        assert_eq!(refs, want, "row {n}");
        let e = sorted(e);
        assert_eq!(parse_element(canon, &reg, true).unwrap(), Item::Element(e.clone()), "row {n}");
        assert_eq!(parse_element(brief, &reg, true).unwrap(), Item::Element(e), "row {n}");
    }
}
