"""Take the arguments agents send as they mean them, before a tool validates them (#573).

Weaker models call tools loosely: an empty string for an argument they mean to leave out, a
``limit`` beyond the maximum, a library's name where its ID goes. A strict schema turns each of
those into a lost turn. This middleware, run on every ``tools/call`` before validation:

- drops an optional argument that is ``null`` or blank: it counts as not given;
- clamps a number outside its schema's ``minimum``/``maximum`` to the range, with a note;
- resolves a library name given as ``library`` or ``libraryId`` to the one library it means
  (retrieval's ``ResolveLibraryName``), with a note; no match or several is an error that lists
  the candidate IDs. A ``library`` holding ``/owner/repo/<ref>`` is split into the ID and ``ref``
  when the call gives no ``ref``;
- still refuses an argument the tool does not have, never ignoring it, but names the tool's real
  arguments in the error.

Notes go in the result: a last text block, and ``notes`` in the structured content of a tool that
has an output schema (each listed output schema declares it). The tool's own answer may carry
notes too, in its structured ``notes``: a ref read as the version it names but for a leading
``v`` (#605), resolved where every caller gets it, REST included. They join the middleware's.
"""

from exactdocs.bootstrap.serving.tool_arguments._middleware import LenientArguments

__all__ = ["LenientArguments"]
