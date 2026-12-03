# unipath (Python)

Pure-Python implementation of the unipath grammar in [../README.md](../README.md): build, parse and
serialize unipaths, resolve a local path into one, and a `unipath` command line. It uses only the
standard library and runs on Python 3.9 or later. The package is `thirdparty.unipath` (the
`thirdparty` namespace is shared, so this project ships no `thirdparty/__init__.py`).

Plan: [../docs/plans/PLAN-python.md](../docs/plans/PLAN-python.md).
Differences from the Go tool: [../docs/notes/golang-v-python.md](../docs/notes/golang-v-python.md).

## Install

```sh
pip install .            # from this folder; installs the `unipath` command
pip install -e .         # editable, for development
```

## Command line

```sh
unipath resolve README.md                # canonical form
unipath resolve -b --json a.txt b.txt    # brief form, JSON
unipath index                            # not implemented yet
python -m thirdparty.unipath --version
```

`resolve` takes the same flags and gives the same output and exit statuses as the Go tool
([../golang/docs/unipath.md](../golang/docs/unipath.md)).

## Library

```python
from thirdparty.unipath import Chain, Form, dev, ns, dat, parse_chain, resolve_path

# generate
chain = Chain.of(
    dev("nvme", hint_serial="S64DNX0T123456"),
    dev("gpt", id_guid="5e2a9a6c-1f08-4b7d-8c41-0d52aa77f19b", id_index=2),
    ns("ext4", "/home/me/a.zip", is_inode=1310725),
    dat(is_hash={"sha256": "ab12"}, is_size=9120),
)
print(chain)                         # canonical form
print(chain.render(Form.BRIEF))      # brief form
print(chain.to_json_list())          # JSON array of element strings

# parse (canonical or brief, one string or a list of element strings)
same = parse_chain(chain.render(Form.BRIEF))
assert same == chain.canonicalize() or same == chain

# resolve a local path
result = resolve_path("/etc/hostname")
print(result.chain, result.partial, result.diags)
```

Keyword arguments to the builders become filters by prefix: `is_size=1` is `is.size=1`,
`hint_volume_id=...` is `hint.volume_id`. `chain.validate()` checks a chain against the valid
transitions in the grammar (README section 2).

## Tests

```sh
PYTHONPATH=src python -m unittest discover -s tests -t .
# differential test against the Go binary (golang/dist/ has prebuilt ones):
UNIPATH_GO_BIN=../golang/dist/unipath-linux-glibc-amd64 PYTHONPATH=src python -m unittest tests.test_go_parity
```

Optional developer tools: `ruff` (configured for `py39`) and `mypy`.

## Releasing

The wheel and sdist are built and attached to the GitHub release by the repository workflow; see [../README.md](../README.md#releasing). The version lives in `src/thirdparty/unipath/_version.py` and must match `golang/cmd/unipath/VERSION` (with PEP 440 spelling: `0.2.0rc1` for `0.2.0-rc1`).
