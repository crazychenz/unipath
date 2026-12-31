use unipath::{Registry, parse_chain};

#[test]
fn shared_validation_vectors() {
    let registry = Registry::standard();
    for line in include_str!("../../testdata/validation.tsv").lines() {
        let (expected, path) = line.split_once('\t').unwrap();
        let chain = parse_chain(path, &registry, false).unwrap_or_else(|e| panic!("{path}: {e:?}"));
        let problems = chain.validate(&registry);
        let actual = if problems.iter().any(|p| p.kind.is_error()) {
            "error"
        } else if problems.is_empty() {
            "ok"
        } else {
            "info"
        };
        assert_eq!(actual, expected, "{path}: {problems:?}");
    }
}

#[test]
fn builders_preserve_raw_steps_and_names() {
    let element = unipath::build::ns("ext4", b"//etc/\xff");
    assert_eq!(element.name, b"/etc/\xff");
    let anchor = unipath::build::anchor("12345678-1234-1234-1234-123456789abc", "example", b"/a");
    assert_eq!(anchor.name, b"a");
}

#[cfg(feature = "json")]
#[test]
fn parses_json_element_arrays() {
    let registry = Registry::standard();
    let chain = unipath::parse_json(r#"["nvme:/","ext4://etc/%FF"]"#, &registry, true).unwrap();
    assert_eq!(
        chain.render(unipath::Form::Canonical, &registry),
        "dev+nvme:/#ns+ext4://etc/%FF"
    );
    assert!(matches!(
        unipath::parse_json("[1]", &registry, true),
        Err(unipath::JsonError::Json(_))
    ));
}
