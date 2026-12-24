# The server names every request

!!! abstract "TL;DR"
    - The server gives every HTTP request a random ID. It is in the `X-Request-Id` header of the
      answer and in `request_id` of every error.
    - The ID is a note on the unhandled exception, so the traceback the server logs anyway ends
      with it.
    - An ID sent by the client is ignored.
    - The web client shows it for a 5xx only.

| | |
|---|---|
| **Status** | Accepted, 2026-12-24 |
| **Scope** | The HTTP app, its log and the web client's error states |
| **Issue** | Closes #1118 |

## Context

A person who reported a 500 could only give the time and the page. Nothing in the answer pointed
to the log entry that explains it.

## Decision

1. **`RequestId` is the outermost middleware** (`bootstrap/serving/request_id.py`). A request the
   Host check, the origin check or the setup guard refuses has an ID too. Those first two answer
   in plain text, so they carry only the header. `rest.add_error_handlers` adds it, because every
   error body needs the ID, and `create_app` therefore calls it after the other middleware.
2. **Every HTTP response has the header**, `/mcp`, the probes and the UI's files included. The
   middleware then needs no list of paths, and `/metrics`, which answers a refused scrape with an
   `ErrorResponse`, has a value for the field.
3. **The ID is 8 random bytes as 16 hexadecimal digits.** That fits on one line of a phone and can
   be read out. It is a label, never a credential. Refusals that must not tell a hidden
   thing from a missing one (404) or a wrong password from an unknown user (401) now differ by the
   ID only, which is random and says nothing about the cause.
4. **The log entry is the one uvicorn already writes.** The middleware adds
   `Request ID: <id>` to the exception with `add_note`, and Python prints notes after the
   exception's message. This also covers a stream that breaks after its headers were sent.
5. **A 5xx the app answers on purpose** (`index_backend_unavailable`, 503) is logged as one
   warning with the ID. Without it the web client would show an ID that is nowhere in the log.
6. **The OpenAPI document names the header in its description** and the field in `ErrorResponse`.
7. **In the web client, `RequestId` draws the line** and the shared error parts take the failed
   query, or the error as `cause`. It reads the ID from the body, so an error page of a reverse
   proxy shows none. A 4xx shows none either, because its sentence already says what to correct.

## Considered options

- **Accept the client's `X-Request-Id`.** Rejected: it would put text of the caller's choice in the
  log, and two requests could share an ID.
- **Log the error a second time in the 500 handler.** Rejected: every traceback would be in the log
  twice.
- **Declare the header on every response in OpenAPI.** Rejected: it adds the same lines to every
  operation of the document and of the generated types, and the web client reads the body.
- **Put the ID in the error's sentence.** Rejected: it could not have a copy button without
  parsing the sentence again.
