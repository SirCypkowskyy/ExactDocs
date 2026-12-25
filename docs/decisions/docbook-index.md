# DocBook files are indexed before they are converted

!!! abstract "TL;DR"
    - Before a version's first DocBook file is converted, all of its DocBook files are read once
      for the entities they declare and once for their elements with an `id`.
    - A converted article lists what it took from other files. That list is part of its key, so a
      changed title or entity gives new chunks and vectors only to the articles that use it.
    - An article that takes nothing from other files keeps the key it had. The converter's version
      stayed at 1 for this change; #1107 raised it to 2 ([below](#amendment-the-converters-version)).
    - The index is not a durable step. A resumed import builds it again if it still has files to
      convert.

| | |
|---|---|
| **Status** | Accepted, 2026-12-24; amended 2026-12-25 (#1107) |
| **Scope** | The `MarkupIndexer` port, `VersionConverters` in the import, `markup/docbook/_index` |
| **Issue** | Closes #1094 and #863 |

## Context

A DocBook book is split over many files. PostgreSQL's `ddl.sgml` writes `&zwsp;`, which only
`postgres.sgml` declares, and `<xref linkend="sql-createtable"/>`, whose title is in
`ref/create_table.sgml`. The converter saw one file at a time, so it left the entity as written
and showed the `id`.

Converted articles are stored under a key made of everything their text depends on
(`converted_key`). Chunks and vectors are reused by that key. Conversion itself is cheap
and runs at every import: 386 PostgreSQL files take about 2 seconds. A key that is too wide is
expensive, because each changed key means new chunks and new vectors.

## Decision

1. **A port for markups whose files refer to each other.** `MarkupIndexer.index` gets the
   version's articles and gives a `MarkupConverter` that knows them all. The import only decides
   when to call it and with which files. What an entity or an `id` is stays in the adapter.
   reStructuredText and AsciiDoc have no indexer, so nothing changes for them.
2. **`ConvertedArticle.used` holds what the text took from the index**: each entity with its value,
   and each cross reference as it was written. `converted_key` adds these to the key. A file that
   uses nothing has the same key as before, so an upgrade gives new chunks and vectors only to the
   articles whose text changes.
3. **The index is built when a batch first converts an article**, from the checkout, and is kept in
   memory for the batches that follow. The same commit and paths give the same index, so it needs
   no checkpoint and no stored type.
4. **Only selected files are read.** The articles come from the import's own list. Parameter entity
   files (`<!ENTITY % version SYSTEM "version.sgml">`) go through `IncludedFiles`, the reader of
   AsciiDoc and reStructuredText includes, with one article's limits for the whole version.
5. **The nearest definition counts.** A file's own definition comes first. Then the files in its
   folder and below it are looked at, then those of the folder above, up to the root. Of several in
   one folder, the first path in sorted order counts. A repository with one book per language
   therefore links each book to itself. For entities, the DOCTYPE of a `book` or a `set` goes before
   that of any other file.
6. **A cross reference shows its target's `xreflabel`, title or first term**, in that order. It
   links to the nearest heading at or above the target. DocBook defines `xreflabel` as the text
   for references, and 835 of PostgreSQL's `xref`s name a list entry that has one and no title.
7. **A heading takes no titles from other files.** Its text decides its anchor, and other files
   link to that anchor. Two titles that refer to each other would have no answer. An `xref` in a
   heading shows the `id`.
8. **A `SYSTEM` entity stays as written.** Its file is an article of its own. It is named in a
   problem only when that file is not among the selected ones.

The limits on one article hold for text from other files too: 2,097,152 characters and 8 levels of
entities. The index takes at most 64 Mi characters for entities and as much for elements. Past that
the files that follow are not indexed, and an article with an unknown `id` says so.

## Considered options

- **Resolve references after conversion.** Rejected. Entities can hold markup, so they must be
  expanded before the XML is parsed. Titles alone would need placeholders in the stored text and a
  second pass over all articles before chunking, which the import does batch by batch.
- **Put a hash of the whole index in the key.** Rejected: one new title would give all of
  PostgreSQL's 386 articles new chunks and vectors.
- **Make the index a durable step.** Rejected: its result would be a stored type to keep compatible
  across releases, to save about half a second when an import resumes.
- **Raise the converter's version.** Not needed. It would also give new keys to the articles whose
  text stays the same.

## Amendment: the converter's version

#1107 changes how the converter writes table spans, footnote references, glossaries, bibliographies
and images without a file. That comes from the article's own text, so `used` says nothing about it,
and without a new key an import would find the old chunks. `_DOCBOOK_VERSION` is therefore 2.

Every DocBook article gets a new key, chunks and vectors at its next import. In PostgreSQL that is
386 articles, 18 of which read differently. The index already gave 365 of them new keys, and no
release came between the two changes, so an upgrade costs 21 more articles. Marking only the
articles that hold one of these constructs would save those, but a missed one would keep its old
chunks without a sign.
