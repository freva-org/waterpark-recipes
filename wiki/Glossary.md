# Glossary

**Agent.** A program that reads and changes files for you on request, such as
Claude Code or Codex. See [Working with agents](Working-with-agents).

**Bit rounding.** Dropping the last digits of each number that carry no real
information (the noise), so that compression works much better. At least 7
bits are always kept.

**Catalogue.** The searchable list of all data on the hub: the Data Browser
(search by facets) and the STAC Browser (browse by product).

**Chunk.** The piece of data that is read or written at once: 16 time steps of
65,536 cells.

**Conservative remapping.** Moving data to another grid by area-weighted
averaging, so that totals and means over an area stay the same.

**Facet.** A search field in the catalogue, such as institute, variable or
frequency.

**fx.** Fixed fields that do not change in time, such as the land mask or the
height of the ground.

**Group.** Data of one frequency and one statistic, such as `1hr/mean` (hourly
means) or `day/max` (daily maxima).

**HEALPix.** A way to divide the sphere into cells of equal area. Level 0 has 12
cells; each level splits every cell into 4. Level 9 has cells of about 12 km,
level 10 of about 6 km.

**Level.** One resolution of the same data: `level_10` is fine, `level_00` is
coarse. Each coarser level is the average of the finer one.

**Publish.** The moment a store gets its final place on the hub. From then on it
never changes, except for new time steps at the end.

**Recipe.** A folder in `recipes/` that describes one dataset: source, licence,
how to open it, and where the result goes.

**Runner.** The program in this repository that turns a recipe into a store
(`recipes run`).

**S3.** A kind of storage reached over the internet, where data is kept as many
small objects. The hub uses it.

**Shard.** Several chunks stored as one object, so that storage holds fewer,
larger objects. Readers can still read single chunks from it.

**Source version.** The provider's version of a dataset, such as `v07b`.

**Staging area.** A place where data waits and is checked before it is
published.

**Store.** One converted dataset on the hub, such as
`gpm-imerg-final-v07b-wp1.zarr`: all its groups and levels in one tree.

**Task.** A piece of a conversion, a few days of one group, that runs on its
own.

**wpN.** Waterpark conversion number N. A new `wp` is a new version of a store
made by us.

**Zarr.** A file format for large arrays that is cut into chunks, so that a
reader fetches only the parts it needs.
