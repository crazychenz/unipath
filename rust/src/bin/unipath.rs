use std::ffi::OsString;
use std::path::PathBuf;
use std::process::ExitCode;

use serde_json::{Value, json};
use unipath::resolve::{Algorithm, Kind, Level, Options, Resolution, resolve};
use unipath::{Form, Item, Registry, render_element, scheme};

const USAGE: &str = "Usage: unipath resolve [flags] path...\n\
    -b, --brief         Print brief paths\n\
    -j, --json          Print a JSON array\n\
    -l, --lines         Print one element per line\n\
    -n, --no-hash       Skip hashing\n\
        --hash A,B     Select file hashes\n\
        --max-bytes N  Skip hashing larger files (0 means unlimited)\n\
    -P, --no-follow     Do not follow a final symlink\n\
    -s, --strict        Treat warnings as errors\n\
    -v, --verbose       Include informational diagnostics\n\
    -h, --help          Print help\n";

#[derive(Default)]
struct Command {
    options: Options,
    paths: Vec<PathBuf>,
    brief: bool,
    json: bool,
    lines: bool,
    strict: bool,
    verbose: bool,
}

impl Command {
    fn parse(args: impl IntoIterator<Item = OsString>) -> Result<Option<Self>, String> {
        let mut command = Self::default();
        let mut args = args.into_iter();
        let mut operands = false;
        let mut hash_names = None;
        while let Some(arg) = args.next() {
            if operands {
                command.paths.push(arg.into());
                continue;
            }
            let Some(flag) = arg.to_str() else {
                command.paths.push(arg.into());
                continue;
            };
            if flag == "--" {
                operands = true;
            } else if let Some(long) = flag.strip_prefix("--") {
                let (key, value) = long
                    .split_once('=')
                    .map_or((long, None), |(key, value)| (key, Some(value)));
                match key {
                    "hash" | "max-bytes" | "sysroot" => {
                        let value = value
                            .map(OsString::from)
                            .or_else(|| args.next())
                            .ok_or_else(|| format!("--{key} needs a value"))?;
                        match key {
                            "hash" => {
                                hash_names = Some(
                                    value.into_string().map_err(|_| "invalid algorithm name")?,
                                )
                            }
                            "max-bytes" => {
                                command.options.max_bytes = value
                                    .to_str()
                                    .and_then(|value| value.parse::<i64>().ok())
                                    .ok_or("invalid --max-bytes")?
                                    .max(0)
                                    as u64
                            }
                            _ => command.options.sysroot = value.into(),
                        }
                    }
                    "help" if value.is_none() => return Ok(None),
                    _ if value.is_none() => command.switch(key)?,
                    _ => return Err(format!("unknown option {flag}")),
                }
            } else if flag.starts_with('-') && flag.len() > 1 {
                for letter in flag[1..].chars() {
                    command.switch(match letter {
                        'h' => return Ok(None),
                        'b' => "brief",
                        'j' => "json",
                        'l' => "lines",
                        'n' => "no-hash",
                        'P' => "no-follow",
                        's' => "strict",
                        'v' => "verbose",
                        _ => return Err(format!("unknown option -{letter}")),
                    })?;
                }
            } else {
                command.paths.push(arg.into());
            }
        }
        if let Some(names) = hash_names {
            command.options.algorithms = names
                .split(',')
                .map(str::trim)
                .filter(|name| !name.is_empty())
                .map(|name| {
                    Algorithm::from_name(&name.to_ascii_lowercase())
                        .ok_or_else(|| format!("unknown hash algorithm: {name}"))
                })
                .collect::<Result<_, _>>()?;
        }
        if command.options.algorithms.is_empty() && !command.options.no_hash {
            return Err("no hash algorithm given".into());
        }
        if command.paths.is_empty() {
            return Err("at least one path is required".into());
        }
        Ok(Some(command))
    }

    fn switch(&mut self, flag: &str) -> Result<(), String> {
        match flag {
            "brief" => self.brief = true,
            "json" => self.json = true,
            "lines" => self.lines = true,
            "no-hash" => self.options.no_hash = true,
            "no-follow" => self.options.no_follow = true,
            "strict" => self.strict = true,
            "verbose" => self.verbose = true,
            _ => return Err(format!("unknown option --{flag}")),
        }
        Ok(())
    }
}

fn level(level: Level) -> &'static str {
    match level {
        Level::Info => "info",
        Level::Warn => "warn",
    }
}

fn result_json(path: &std::path::Path, result: &Resolution, registry: &Registry) -> Value {
    let real_path = result.real_path.to_string_lossy();
    #[cfg(windows)]
    let real_path = real_path.strip_prefix(r"\\?\").unwrap_or(&real_path);
    let mut value = json!({
        "input": path.to_string_lossy(),
        "real_path": real_path,
        "kind": match result.kind { Kind::File => "file", Kind::Directory => "dir", Kind::Other => "other" },
        "complete": !result.partial,
        "canonical": result.chain.render(Form::Canonical, registry),
        "brief": result.chain.render(Form::Brief, registry),
        "elements": result.chain.items().iter().filter_map(|item| {
            let Item::Element(element) = item else { return None; };
            let mut entry = json!({
                "scheme": scheme(element, Form::Canonical, registry),
                "canonical": render_element(element, Form::Canonical, registry),
                "brief": render_element(element, Form::Brief, registry)
            });
            if !element.filters.is_empty() {
                entry["filters"] = Value::Array(element.filters.iter().map(|filter| {
                    let mut item = json!({
                    "key": String::from_utf8_lossy(filter.key()),
                    "value": String::from_utf8_lossy(&filter.value),
                    });
                    if let Some(source) = filter.source() {
                        item["source"] = json!(source);
                    }
                    item
                }).collect());
            }
            Some(entry)
        }).collect::<Vec<_>>(),
    });
    if !result.diagnostics.is_empty() {
        value["diagnostics"] = Value::Array(
            result
                .diagnostics
                .iter()
                .map(|item| json!({"level": level(item.level), "msg": item.message}))
                .collect(),
        );
    }
    value
}

fn run(command: Command) -> u8 {
    let registry = Registry::standard();
    let form = if command.brief {
        Form::Brief
    } else {
        Form::Canonical
    };
    let mut output = Vec::new();
    let mut status = 0;
    for path in &command.paths {
        let input = path.to_string_lossy();
        let result = match resolve(path, &command.options) {
            Ok(result) => result,
            Err(error) => {
                status = 1;
                if command.json {
                    output.push(
                        json!({"input": input, "complete": false, "error": error.to_string()}),
                    );
                } else {
                    eprintln!("unipath: {input}: {error}");
                }
                continue;
            }
        };
        if result.partial && status == 0 {
            status = 2;
        }
        if command.strict
            && result
                .diagnostics
                .iter()
                .any(|item| item.level == Level::Warn)
        {
            status = 1;
        }
        if command.json {
            output.push(result_json(path, &result, &registry));
        } else {
            for item in &result.diagnostics {
                if item.level == Level::Warn || command.verbose {
                    eprintln!("unipath: {input}: {}: {}", level(item.level), item.message);
                }
            }
            if result.partial {
                eprintln!("unipath: {input}: partial: the chain below has steps missing");
            }
            if command.lines {
                for element in result.chain.to_strings(form, &registry) {
                    println!("{element}");
                }
            } else {
                println!("{}", result.chain.render(form, &registry));
            }
        }
    }
    if command.json {
        println!(
            "{}",
            serde_json::to_string_pretty(&output).expect("serializing JSON values")
        );
    }
    status
}

fn main() -> ExitCode {
    let mut args = std::env::args_os().skip(1);
    match args.next().as_deref().and_then(|arg| arg.to_str()) {
        Some("resolve") => match Command::parse(args) {
            Ok(Some(command)) => ExitCode::from(run(command)),
            Ok(None) => {
                print!("{USAGE}");
                ExitCode::SUCCESS
            }
            Err(error) => {
                eprintln!("unipath resolve: {error}\n{USAGE}");
                ExitCode::FAILURE
            }
        },
        Some("--version" | "-V" | "version") => {
            println!("unipath {}", env!("CARGO_PKG_VERSION"));
            ExitCode::SUCCESS
        }
        Some("--help" | "-h" | "help") => {
            print!("{USAGE}");
            ExitCode::SUCCESS
        }
        None => {
            eprint!("{USAGE}");
            ExitCode::FAILURE
        }
        Some(command) => {
            eprintln!("unipath: unknown command {command}\n{USAGE}");
            ExitCode::FAILURE
        }
    }
}
