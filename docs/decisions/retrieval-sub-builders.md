# Retrieval's build takes records and delegates to sub-builders

!!! abstract "TL;DR"
    - `RetrievalModule.build` takes six records of driven adapters plus the clock and the
      tracer, instead of 62 loose arguments. `RetrievalModule`'s fields did not change.
    - The build hands the construction to sub-builders, one per topic, each with a named
      result. Each one was at or under 15 inputs and 15 origins when it was added, and a new
      one has to be.
    - A sub-builder is a real seam: one topic, an honest name, its own measured origins. A
      helper that only moves constructors out of sight is not one.
    - The two composers name little besides records and sub-builders. `RetrievalModule.build`
      names the six records, the six sub-builders, `Clock` and the `SearchTracer` port.
      `Foundation.build` names the six records, its five shared sub-builders, `Clock` and
      `SearchTracer`, and builds `UntracedSearches` and `SystemClock`. Moving the use cases
      (#878) changes the topic sub-builders and, for `UntracedSearches`, `Foundation.build`.
      Splitting the ports (#881) changes the builders listed under [How sub-builders interact
      with builder-origins](#how-sub-builders-interact-with-builder-origins).
    - A test pins the build's parameters to the six records plus `clock` and `tracer`. It caps
      each record at 15 fields. `Agents` is at 15, so the next agent setting needs a new record.
    - Since #980 builder-origins charges a builder for the record fields it reads, so the ports
      a sub-builder reads through a record count for it. Nine retrieval sub-builders went over
      15 origins that way and are recorded as debt (see [Measured](#measured)).
    - `Container.build` and `ReadSide.build` take retrieval's AI stand-ins for tests and the eval
      suite as one record, `RetrievalStandIns` (#977), so the #881 split keeps them at or
      under their limits.

| | |
|---|---|
| **Status** | Accepted, 2026-12-17 |
| **Scope** | `packages/exactdocs/src/exactdocs/retrieval/module/`, `bootstrap/_wire/read_side/` (`_retrieval_inputs.py` was `bootstrap/_retrieval_inputs.py` until #922), `bootstrap/container.py`, `bootstrap/ai/stand_ins.py` |
| **Issue** | #972, under #802; unblocks #878 and #881. Amended by #977 (bootstrap's stand-ins) and #980 (record fields count) |
| **Decided by** | The owner allowed the build's signature to change on 2026-12-17, after the review of #973. The layout below was decided under the owner's standing autonomy |

## Context

The builder rules in [Architecture debt](debt.md) count two things for every builder: its
inputs (parameters) and its origins. An origin is a module that defines a name the builder
uses, found after following re-exports. Annotations count as uses, and so do the helpers of
the builder's own module. A helper in another module is not followed. That module counts as
one origin.

`RetrievalModule.build` in `retrieval/module.py` had 62 parameters and exactly 15 origins. Two
pieces of planned work would have pushed the origins far past the limit.

- #878 splits `use_cases/_search.py`, and the build constructed almost every public class
  there. Its first wave moved 31 definitions into 26 modules and raised the build to 39
  origins ([measurement](https://github.com/SirCypkowskyy/ExactDocs/issues/878#issuecomment-7798561967)).
- #881 splits `ports/driven.py` by capability, and the build named 41 of its protocols in
  its parameter annotations. A trial split raised the build to 27 origins and
  `ReadSide.build` to 19 (#973).

So no class could leave `_search.py`, and no port could leave `driven.py`, until the build
stopped naming them.

## Decision

### The build takes records

`RetrievalModule.build(*, catalog, stores, policy, providers=None, spending=None, agents=None,
clock=None, tracer=None)`. Each record is a frozen dataclass in `retrieval/module/_inputs/`,
exported from `exactdocs.retrieval`:

| Record | What it holds |
|---|---|
| `CatalogReads` | What retrieval reads from the catalog: versions, libraries, articles, titles, instruction files |
| `IndexStores` | The chunks, the full-text index, the vector store and the external backends |
| `SearchPolicy` | Library roles, each library's mode, the mode rules, the reranking choices and the `query-docs` budget |
| `ModelProviders` | Provider profiles, roles, the model factory, the secret box and the embedding settings |
| `Spending` | The spend ledger, prices, budgets and call rates |
| `Agents` | The explorer, the answering agent, HyDE's writer, their limits and their answer caches |

Every old argument is a field of exactly one record, under the same name and with the same
default. `agent_cache_scope` keeps its default, `"library"`, but its type and description
changed. Its type is now `AgentCacheAudience`, a `Literal["library", "caller"]` alias in
`retrieval.models` that the settings (`[ai.agentic_cache] scope`) and
`AgentAnswerCaching.audience` share. Its description was reworded to fit the field. `clock` and
`tracer` stay loose: most tests pass one of them and nothing else.

A record groups the adapters one caller supplies together. Grouping them was the only way to
keep the build's signature from naming every port: the origins rule counts annotations. A
record counts as one origin for a builder that takes it and passes it on. Since #980 a builder
that reads a field is also charged for the modules the field's annotation names, so the ports
are counted where they are used. Records still hold one caller's adapters under an honest
name, and only those (see the rules below).

### The build delegates to sub-builders

| Sub-builder | Result | Builds |
|---|---|---|
| `Foundation.build` (`_shared/_foundation.py`) | `Foundation` | The objects every topic shares, through the five below |
| `Backends.build` (`_shared/_backends.py`) | `Backends` | The indexes with the external backends wrapped around them |
| `AiServices.build` (`_shared/_ai.py`) | `AiServices` | The provider configuration, the spend and the embedding runs |
| `Caches.build` (`_shared/_caches.py`) | `Caches` | The answer caches and their prune |
| `built_pipelines` (`_shared/_pipelines.py`) | a mode-to-pipeline map | The pipeline of each mode that can run |
| `vector_pipelines` (`_shared/_vector_modes.py`) | a mode-to-pipeline map | `hybrid`, `vector` and HyDE, for `built_pipelines` |
| `agentic_pipeline` (`_shared/_agentic.py`) | `AgenticPipeline`, or `None` | `agentic`, for `built_pipelines` |
| `retrieval_modes` (`_shared/_modes.py`) | `RetrievalModes` | The modes, their rules and the reranker |
| `Searches.build` (`_searching.py`) | `Searches` | The eight search and read ports |
| `Answers.build` (`_answering.py`) | `Answers` | Agentic answers and their availability |
| `ChunkUpkeep.build` (`_upkeep.py`) | `ChunkUpkeep` | Indexing, removing, collecting and rebuilding |
| `ModeAdministration.build` (`_mode_administration.py`) | `ModeAdministration` | Library, account and role modes |
| `AiAdministration.build` (`_ai_administration.py`) | `AiAdministration` | Providers, embedding jobs and spend reports |

The build makes the foundation, then the five topic results, and copies their fields into
`RetrievalModule`. Each topic result has the same field names as the module, so the copy reads
as a list. A result with one value is returned as it is, as the [builder results
rule](../architecture/conventions.md#source-architecture-report) allows.

Each object is still built once. One `AiSpend`, one set of caches and one `RetrievalModes`
serve every use case, as before.

### Bootstrap fills the records

`bootstrap/_wire/read_side/_retrieval_inputs.py` has one function per record, and
`ReadSide.build` calls them. Each function is a builder the rules measure on its own. Without
them, the read side would have named six record modules on top of what it names now and gone
over 15 at once.

### Bootstrap's stand-ins

Added for #977. `Container.build` and `ReadSide.build` took five of retrieval's AI adapters as
loose parameters, for tests and the eval suite: `model_roles`, `pipelines`, `model_factory`,
`embedding_models` and `agent_reads`. Each annotation named a driven port, so the #881 split
would have raised `ReadSide.build` from 13 origins to 17 and `Container.build` from 20 to 23.
Both now take `retrieval: RetrievalStandIns | None`, a frozen record in
`bootstrap/ai/stand_ins.py` with those five fields, each `None` by default as the parameters
were. `ReadSide.build` hands each field to the `_retrieval_inputs.py` function that took the
parameter before, so every stand-in reaches the same place with the same meaning.

- The record follows `SignInStandIns` (`bootstrap/access/sign_in.py`), which `Container.build`
  already took for the identity domain's stand-ins: the same shape, named for the domain it
  stands in for.
- It lives in `bootstrap/ai/` because its five fields are retrieval's AI adapters. The packages
  of its two builders, `bootstrap/` and `bootstrap/_wire/`, are at the package width limit.
- `searchers` stays a parameter of `ReadSide.build`. It is production wiring, the identity
  domain's searchers that `Container.build` hands over, and no test or eval passes it.
- `tests/architecture/test_bootstrap_stand_ins.py` reads both signatures. Their parameters are
  pinned, and their `retrieval` parameter is the record. Neither names a retrieval port except
  `ReadSide.build`'s `Searchers`. The record holds the five pinned stand-ins, all `None` by
  default, and nests no group. No production code fills it.

## Adding a sub-builder

Add one when a topic of driving ports grows, or when a sub-builder nears 15 origins because the
use cases it builds moved into modules of their own.

1. It builds one topic, and its name says which. A reader looking for where `plan_embedding`
   is made should guess the module.
2. It returns a named, documented record, or the one value it builds.
3. It takes the records and shared results it needs, and no more. Passing `Foundation` is
   fine. Passing it to reach a record the sub-builder could take directly hides that record.
4. It stays at or under 15 inputs and 15 origins. The composers (`RetrievalModule.build`,
   `Foundation.build`) are at 14. Before adding a fifth topic result to the build, check that
   number.
5. It is never a way to hide origins. A helper in another module that builds classes for a
   builder that still owns them only moves the count out of sight. A use case that builds the
   classes it is given, or a bundle class that exists only to be one origin, is the same. If a
   reviewer cannot name the topic, it is not a sub-builder.

A record follows the same rules: one group of adapters a caller supplies together, named for
what it holds, 15 fields at most. A new record needs a caller that fills it as a group, the way
`bootstrap/_wire/read_side/_retrieval_inputs.py` fills each one in one function. A record that
only gathers ports so a builder names fewer modules no longer lowers anyone's count: every
builder that reads its fields is charged for them (#980).

## How sub-builders interact with builder-origins

- The rule counts the modules a builder names, its annotations included, and follows helpers
  only inside its own module. A sub-builder in another module counts once for its caller, and
  is measured in full on its own. Nothing goes uncounted.
- A record in another module counts once for a builder that takes it and passes it on. A
  builder that reads one of its fields is charged for the modules the field's annotation names
  (#980), as if it took that field as a parameter, and a field holding one record continues the
  read: `shared.backends.chunks` charges `_shared/_backends.py` and the chunk repository's
  module. `Searches.build` reads eleven driven ports that way; the rule now counts their
  modules (`tests/architecture/test_builder_record_fields.py` pins it). Before #980 the rule
  followed a class only inside the builder's own module, so the ports in a record's fields
  counted for no builder, and `tests/architecture/test_retrieval_records.py` held the gap
  with a pin on the records, a cap of 15 fields, no nested group, and one production filler per
  record. The filler check is gone: it could not see `copy.replace`, `__replace__`, an aliased
  record class, a string annotation, or a copy of an attribute or an unannotated variable, and
  a second filler no longer hides anything, since every reader is charged for the fields. The
  pin, the cap and the nesting check stay as the layout this ADR decides.
- Moving a use case changes the origins of the sub-builder that builds it, and of
  `Foundation.build` for `UntracedSearches`. Splitting a port module changes the origins of
  every builder that names a port, in its code or its signature:
    - in retrieval: `RetrievalModule.build` and `Foundation.build` (`SearchTracer`),
      `Backends.build`, `Caches.build`, `built_pipelines`, `vector_pipelines`,
      `agentic_pipeline` and `retrieval_modes`;
    - in bootstrap: `agents`, `search_policy` and `model_providers` in
      `_retrieval_inputs.py`, and `ReadSide.build` (`Searchers`). Since #977,
      `Container.build` names no retrieval port.

  A builder that reads a port through a record field is charged for the port's module too
  (#980), so splitting a port module also changes every sub-builder that reads one of its
  ports. A name resolves to the private module that defines it, even behind a package facade
  such as `ports/driven/__init__.py`, so a split behind the facade raises those builders even
  though their imports do not change (#1004).

## Measured

On develop at 84dd19f8, `RetrievalModule.build` had 62 inputs and 15 origins. After this
change:

| Builder | Origins | Inputs | With #878 wave 1 | With the #881 trial split |
|---|---|---|---|---|
| `RetrievalModule.build` | 14 | 8 | 14 | 14 |
| `Foundation.build` | 14 | 8 | 14 | 14 |
| `AiAdministration.build` | 5 | 3 | 14 | 5 |
| `AiServices.build` | 9 | 6 | 12 | 9 |
| `built_pipelines` | 10 | 7 | 12 | 10 |
| `retrieval_modes` | 8 | 5 | 10 | 8 |
| the other six | 3 to 6 | 1 to 4 | 4 to 8 | 3 to 6 |
| `ReadSide.build` | 13 | 14 | 13 | 17 |

`ReadSide.build` goes over with the #881 split because its own signature names six ports for
tests and the eval suite. `Container.build` names the same ports and would rise from 20 to 23
origins. Grouping those stand-ins is #977.

After #977, on develop at 383b8e31, with and without the trial split
(`local-881-full-split`) on top. Origins are those the ledger counts, helpers of the builder's
own module included:

| Builder | Before #977 | Before #977, with the split | After #977 | After #977, with the split |
|---|---|---|---|---|
| `ReadSide.build` origins | 13 | 17 | 13 | 13 |
| `ReadSide.build` inputs | 14 | 14 | 10 | 10 |
| `Container.build` origins | 20 | 23 | 19 | 19 |
| `Container.build` inputs | 17 | 17 | 13 | 13 |

With the split, no builder row rises. The split's own `ports/driven/__init__.py` re-exports
names from the subpackages `_ai/` and `_indexes/`, which the `deep-reexport` rule reports; #881
has to settle that layout.

#881 settled it: `ports/driven/__init__.py` imports only from its direct children, and each of
`_ai/` and `_indexes/` re-exports its own modules. Measured on develop at 04e0c461, before and
with the split, every builder that names a port stays at or under 15 origins. Five rise, because
the ports they name now come from more than one module:

| Builder | Origins before | Origins with the split |
|---|---|---|
| `built_pipelines` | 12 | 13 |
| `model_providers` in `_retrieval_inputs.py` | 6 | 8 |
| `Generation.build` in `bootstrap/_wire/generation.py` | 8 | 9 |
| `AiModels`' methods in `bootstrap/ai/models.py` | 11 to 12 | 12 to 13 |
| `AiRuntime.model_factory` in `bootstrap/ai/runtime.py` | 4 | 5 |

`RetrievalModule.build` and `Foundation.build` stay at 14, `ReadSide.build` at 13 and
`Container.build` at 19, and no other builder that names a port changes.

#878's fourth wave moved the five pipelines out of `use_cases/_search.py`, each into a module of
its own under `use_cases/_pipelines/`. `built_pipelines` named all five, so it would have gone
from 13 origins to 17. It now builds `bm25` and asks two sub-builders for the rest, one per
topic: `vector_pipelines` for the modes that search vectors, which share one `HybridPipeline`,
and `agentic_pipeline` for the agent. Measured on develop at 17f1810f with the wave on top:

| Builder | Origins before | Origins after |
|---|---|---|
| `built_pipelines` | 13 | 12 |
| `vector_pipelines` | (new) | 12 |
| `agentic_pipeline` | (new) | 9 |
| `Caches.build` | 8 | 9 |
| `retrieval_modes` | 10 | 11 |

The fifth wave moved the rest of `_search.py`: `RetrievalModes` into `use_cases/_modes/`, the
search across libraries into `use_cases/_across/` and the answers into `use_cases/_questions/`.
No sub-builder was needed. `Answers.build` names the two answer use cases, which now come from
two modules, so it goes from 7 origins to 8. `retrieval_modes` stays at 11, `Searches.build` at
11 and `ModeAdministration.build` at 13, and no other builder changes.

Measured again for #980 on develop at 313f03cd (the tree of v0.16.0), when the rule started
counting the record fields a builder reads. Nine retrieval sub-builders and five bootstrap
builders went over 15, and three bootstrap rows grew. All of them are base debt the changed
checker finds in the base tree, recorded in `retrieval.tsv` and `bootstrap.tsv`:

| Builder | Before | Read through record fields | After |
|---|---|---|---|
| `AiAdministration.build` | 14 | 9 | 23 |
| `AiServices.build` | 12 | 11 | 23 |
| `vector_pipelines` | 12 | 10 | 22 |
| `ModeAdministration.build` | 13 | 8 | 21 |
| `Answers.build` | 8 | 12 | 20 |
| `retrieval_modes` | 11 | 8 | 19 |
| `Searches.build` | 11 | 7 | 18 |
| `agentic_pipeline` | 9 | 7 | 16 |
| `ChunkUpkeep.build` | 12 | 4 | 16 |
| `built_pipelines` | 12 | 1 | 13 |
| `Caches.build` | 9 | 2 | 11 |
| `RetrievalModule.build`, `Foundation.build` | 14 | 0 | 14 |
| `create_app` (bootstrap) | 21 | 10, and 4 through helpers | 35 |
| `build_ingestion` (bootstrap) | 21 | 8 through `_imports` | 29 |
| `_imports` (bootstrap) | 9 | 8 | 17 |
| `build_mcp` (bootstrap) | 17 | 6, and 3 through helpers | 26 |
| `build_identity` (bootstrap) | 14 | 3, and 1 through a helper | 18 |
| `sign_in_providers` (bootstrap) | 15 | 2 | 17 |
| `ai_configuration` (bootstrap) | 12 | 1, and 3 through helpers | 16 |
| `CatalogForIngestion.of` (bootstrap) | 15 | 1 | 16 |

The two composers stay at 14: they pass records on and read no field. Bringing the nine
sub-builders back to 15 means splitting them by topic, as rule 4 asks.

## Consequences

- Callers name records: `RetrievalModule.build(catalog=CatalogReads(...), stores=IndexStores(...),
  policy=SearchPolicy(library_modes=...))`. Every test that built the module was rewritten
  mechanically, one argument to one field.
- Five ledger rows on `retrieval/module.py` retired: the 47 extra inputs, the 545 extra lines,
  two extra classes and the documented `agent_cache_scope`. The documented
  `AgentAnswerCaching.audience` in `use_cases/_search.py` retired with the shared alias.
  `module.py` had one more row, `class-helper` for `_searches`, which retired when the helper
  was inlined into `Searches`. No row moved, so none needed `module.py` in its fifth field.
- The docstring of `RetrievalModule.build` lost its `Args:` entries. Each moved to the field of
  its record unchanged, except `agent_cache_scope`, whose description was reworded.
- `bootstrap/` has nine modules at its root, the package width limit. The next bootstrap module
  goes in a subpackage.
