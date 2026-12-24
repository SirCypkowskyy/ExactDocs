# Inheritance is an exception with named cases

!!! abstract "TL;DR"
    - New classes are composed: a class holds its collaborators as fields.
    - Five cases may inherit: errors and enums, DTOs and ports, a library's extension point,
      variants of an index backend, and one class cut across modules of its own package.
    - A cut class is one line of private bases with no overrides. Past three classes, the pull
      request says why the parts belong in one object.

| | |
|---|---|
| **Status** | Accepted, 2026-12-24 |
| **Scope** | Every class in `packages/*/src` |
| **Issue** | #802 |
| **Decided by** | Taken under the owner's standing autonomy, while #802 split the last modules over 300 lines |

## Context

[Conventions](../architecture/conventions.md) said that exceptions were the only inheritance in the
codebase. That was no longer true:

- Pydantic DTOs and `Protocol`s extend each other.
- Adapters and bootstrap subclass the class a library asks for: FastMCP's `TokenVerifier` and
  `Middleware`, Pydantic AI's `WrapperModel`, docutils' `Directive`, SQLAlchemy's `QueuePool`.
- An index backend with hybrid search extends the one without it (`QdrantHybridVectorBackend`).
- The 300-line limit on a module cut classes that were longer than that by themselves.
  `GitCli` or `SqliteManifestRepository` is now a line of dataclasses, each in its own module and
  each adding methods to the one before. Callers still build and hold one object.

The longest lines are `DbosJobWorker` (six classes), then `GitCli` and both manifest repositories
(five).

## Decision

1. Prefer composition. When a class grows past the module limit, first look for a responsibility
   that can become its own class or a module of functions.
2. Inheritance is allowed for:
    - errors and enums;
    - DTOs that extend a DTO, and ports that extend a port;
    - a library's extension point, in an adapter or in bootstrap;
    - variants of an index backend (with and without hybrid search, or search and vectors on one
      connection), inside that backend's module or package;
    - one class cut across private modules of its own package, when its methods share the same
      state and step 1 finds no boundary.
3. A cut class keeps these limits:
    - one line in one package, with no multiple inheritance;
    - only the last class is built, exported or used as a type. Its bases stay in private modules;
    - no class overrides a method or redefines a field of its base;
    - every class in the line keeps the dataclass flags. A base without `slots=True` would give
      every instance a `__dict__`.
4. Three classes is where a review asks for a reason. The lines of four to six that #802 made stay.
5. Adapters and use cases never inherit from a port.

## Alternatives

| Alternative | Why not |
|---|---|
| Make inheritance the normal way to split a class | It would turn a workaround for file length into the default design, and hide classes that do too much |
| Turn every line into composition | The parts share a connection, a lock or a cache, so each needs a field for it and forwarding methods. It rewrites adapters that work, with no evidence that each one needs it |
| Keep the old rule | It was false, and nothing enforced it |
| A test that caps a line at three classes | It would start with a list of exceptions, and length alone does not show whether the parts belong together |

## Consequences

- These limits are checked in review. No test enforces them.
- The `module-size` rule measures files. A class cut this way can still be too large, so the
  length of its line is the thing to look at.
- One class fits none of the cases and stays: `Repeats`, the repetition limit that the AsciiDoc
  and reStructuredText converters' contexts both extend.
- The reason in [Providers and models](ai-retrieval/providers.md) for not subclassing Pydantic AI's
  `EmbeddingModel` no longer rests on a general ban. The `Embeddings` port stays.
