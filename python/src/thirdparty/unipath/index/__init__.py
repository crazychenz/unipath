"""Reserved for indexing media (archives, disc images, compressed streams, buckets).

Not implemented. Importing this module fails on purpose, so nothing can silently depend
on it before the design exists (see docs/plans/PLAN-python.md, section 8).

The intended shape, as a sketch only:

* An *indexer* takes a resolved Chain (the container so far) and yields its children
  as (Element, Facts) pairs, where Facts is thirdparty.unipath.resolve.common.Facts
  (size, mtime, hash). Every element it yields is an ordinary Element, so the model needs
  no change. Streams are hashed with thirdparty.unipath.hashing.compute(), which takes
  any binary file object.
* Drivers (zip, tar, gzip, qcow2, ...) are added with registry.register_driver() or the
  "thirdparty.unipath.drivers" entry-point group.
* Indexers are found by driver name through the "thirdparty.unipath.indexers"
  entry-point group, which is reserved and not read yet.
"""

MESSAGE = "unipath index: not implemented yet"

raise NotImplementedError(MESSAGE)
