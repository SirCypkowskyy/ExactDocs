# Fixture AsciiDoc documentation

A small, fictional AsciiDoc documentation set ("Acme Server", a server and its TLS setup), modelled
on the layout and constructs of Keycloak's `docs/guides` and `docs/documentation` (#752). The
content is original. Only `guide/` is used: tests copy it into a branch of a private copy of the
fixture docs repository (`features/steps/asciidoc_steps.py`), next to its Markdown `docs/`.

| Need | Where |
|---|---|
| attributes defined in a shared file, included by every guide | `guide/shared/attributes.adoc` |
| document title, header lines, `==` / `===` sections, `[[id]]`, `<<xref>>` | `guide/server/tls.adoc` |
| `include::` of a partial (with `leveloffset`) and of tagged source code | `guide/server/tls.adoc`, `partials/`, `examples/` |
| `ifeval` / `ifdef` / `ifndef` on the edition attributes | `guide/server/tls.adoc` |
| `[source,bash]` and `[source,java]` listings, a callout list | `guide/server/tls.adoc` |
| `NOTE:` and `[WARNING]` admonitions, a `|===` table with a header | `guide/server/tls.adoc` |
| an undefined attribute (left as written) | `guide/server/tls.adoc` (`{not_defined}`) |
| an include that cannot be read (named in the article and in the job's problems) | `guide/server/broken.adoc` |
| a second guide that links to the first one (`xref:`) | `guide/server/index.adoc` |
