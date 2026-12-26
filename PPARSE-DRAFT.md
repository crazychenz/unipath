## Draft pparse selectors

The following additions are proposed for milestone review. An element
`dat+slice:/?offset=O&length=L` selects L bytes at zero-based byte offset O
of its parent data source. O and L are nonnegative decimal integers. Both
are required. A range that exceeds a known final length fails resolution.

An element `ns+pparse:/I0/I1?...` selects a zero-based ordered child-index path in a parse tree.
Its selecting query fields `id.parser` and `id.pversion` give the parser
identifier and version. `id.fixed` gives the fixed-state digest when
fixed state is nonempty. The empty path addresses the parse root. All
three selectors contribute to identity when present. A named format part
can instead use `ns+FORMAT:/NAME`, such as
`ns+safetensors:/layer.weight`.

A selecting `id.*` value can refer to another entity by its complete
canonical unipath string, encoded as a query value using the existing
percent-encoding rules. The decoded value is interpreted as a unipath only
for a driver and key that the registry declares as a reference (section 7,
"input and output types"); for any other key it stays an opaque string.

**Identity of a reference.** In the element's identity string, a reference
value is replaced by the referenced entity's UUID (lowercase, hyphenated),
not by its spelling. Two spellings of the same entity (escaping, key order,
an unresolved and a resolved alternate key) therefore give the same
identity, and the referenced entity must be derivable (resolved) before the
referring element's UUID can be computed. A relative reference (a path
without a scheme) is first resolved against a base the driver defines, for
example the directory of the referring file, and then identified the same
way.

**Cycles.** Resolving a reference must not need the referring element's own
identity. An implementation keeps the chain of references being resolved
and reports a cycle when a reference reaches an entity already on that
chain.

For a safetensors index at
`file:///models/model.safetensors.index.json`, weight-map entry
`"layer.weight": "model-00001-of-00002.safetensors"` resolves the
relative shard against the index directory. The tensor can be named as

`file:///models/model-00001-of-00002.safetensors#ns+safetensors:/layer.weight`.

The index itself can name the same tensor through its weight map, with the
shard as a reference in `id.shard` (declared as a reference by the
`safetensors-index` driver):

```
file:///models/model.safetensors.index.json#ns+safetensors-index:/layer.weight?id.shard=model-00001-of-00002.safetensors
```

The relative value resolves against the index's directory to
`file:///models/model-00001-of-00002.safetensors`, and the identity string
holds that entity's UUID. Written absolute, the same element is

```
file:///models/model.safetensors.index.json#ns+safetensors-index:/layer.weight?id.shard=file%3A%2F%2F%2Fmodels%2Fmodel-00001-of-00002.safetensors
```

and both spellings derive the same UUID.

A multi-input derived source may select its inputs with encoded
`id.input` query values (one per input, in input order) in the same way. Literal `#`, `?`, `&`, `=` and percent signs
inside the referenced path are percent-encoded in the outer query value.
