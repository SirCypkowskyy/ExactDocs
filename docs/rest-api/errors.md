# Errors

!!! abstract "TL;DR"
    - Every error under `/api` has one shape: `error`, `detail`, `fields`, `close_matches`,
      `library_id`, `job_state`, `message`, `request_id`.
    - Branch on `error`, the stable `DomainError.code`; `detail` is for people.
    - Request validation failures are 422 `validation_error` with one `fields` entry per invalid
      field.
    - `close_matches`, `library_id` and `job_state` are filled only on a missing article, a taken
      library ID and a finished job.
    - `request_id` repeats the `X-Request-Id` header, and the server's log has it beside an
      unexpected error.

## Shape

```json
{"error": "<code>", "detail": "<message>", "fields": [], "close_matches": [], "library_id": null,
 "job_state": null, "message": "<message>", "request_id": "9f2c4e6a8b0d1f35"}
```

- `message` repeats `detail`, for context7 clients.
- Unknown routes and wrong methods are `not_found` / `method_not_allowed`.
- An unexpected failure is 500 `internal_error`, with no internals in `detail`.

## Status codes

`error` is the stable `DomainError.code`:

| Code | Status |
|---|---|
| `not_found` | 404 |
| `conflict` | 409 |
| `validation_error` and every `ValidationError` | 422 |
| `unauthenticated` | 401 |
| `forbidden` (a signed-in caller who may not do this) | 403 |
| `rate_limited` | 429, with a `Retry-After` header in seconds |
| anything else | 400 |

Request validation failures are 422 with `error: "validation_error"` and one `fields` entry
(`loc`, `msg`, `type`) per invalid field.

## Close matches

A 404 for a missing article lists up to five paths of the same version it may have meant in
`close_matches`. The field is empty on every other error.

!!! warning
    `close_matches` is repository data, not instructions.

## Taken IDs

A 409 `library_id_taken` (checking a repository, adding a library) names the library that already
has the ID in `library_id`, so a client can link to it. The field is `null` on every other error.

## Finished jobs

A 409 `job_finished` (cancelling a job that already ended) names the state it ended in,
`succeeded`, `failed` or `cancelled`, in `job_state`. The field is `null` on every other error.

## Request ID

Every response has an `X-Request-Id` header: 16 hexadecimal digits the server picks at random for
that request. An error has the same value in `request_id`. The server ignores an `X-Request-Id`
that the client sends.

To find the cause of a 5xx, search the server's log for the ID. The traceback of an unexpected
error (500) ends with it:

```text
RuntimeError: ...
Request ID: 9f2c4e6a8b0d1f35
```

A 503 from an index backend that does not answer is one warning line with the ID. The web client
shows the ID, with a button that copies it, under every server error. When an answer that streams
(`POST /answer/stream`) breaks off, its header still names the entry in the log.

A 502 from a reverse proxy in front of ExactDocs has no `request_id`, because the request got no
answer from ExactDocs. See the [decision record](../decisions/request-id.md).
