# The release check

!!! abstract "TL;DR"
    - The server can tell operators, in a banner of the web UI, that a newer ExactDocs release is
      out. The check is off until an operator switches it on.
    - When on, it asks PyPI's JSON API at most once a day, through the instance's outbound proxy,
      with nothing but a generic user agent.
    - Versions are compared as PEP 440 versions; a development build, a build newer than the
      latest release and a pre-release never raise the banner.

| | |
|---|---|
| **Status** | Accepted, 2026-12-02 |
| **Scope** | `bootstrap/serving/release_check.py`, the `update_check` setting, `GET` and `PUT /api/v1/instance/release-check`, the web UI's instance banner and *Overview* |
| **Issue** | #736 |

## Context

Operators learn about a release only by watching GitHub or PyPI. Instances stay on old releases
and miss fixes, security fixes included. ExactDocs otherwise makes no connection nobody asked for
([the no-outbound guarantee](ai-retrieval/configuration.md#offline-and-no-outbound-guarantees)),
and FastMCP's own update check is turned off for that reason.

## Decision

**Off by default.** A self-hosted server that calls home without being asked breaks the
no-outbound guarantee, shows up in egress logs of networks that allow nothing but their proxy, and
tells a third party that an instance runs somewhere. Off, the server makes no request of any
kind. `update_check` in the configuration (`EXACTDOCS_UPDATE_CHECK`, or `update_check` in
`exactdocs.toml`) switches it for good; unset, an operator switches it on *Overview* in the web
UI. The configuration wins, and the web UI then shows the switch without letting it change.

**The switch and the last answer live in the database.** On PostgreSQL every process has its own
data directory, so a file there would give each process its own switch. One row in
`bootstrap_release_check` holds the web UI's switch, the latest release and the time of the last
request: every process follows the same switch, and a restart or another process does not ask
again within the day.

**PyPI, not GitHub Releases.** `GET https://pypi.org/pypi/exactdocs/json` names the latest
release that is not a pre-release or yanked (`info.version`), has no rate limit for anonymous
callers, and is the index `uvx exactdocs` installs from, which networks that install ExactDocs
already allow. GitHub's REST API allows 60 anonymous requests an hour per address, which a
company's shared egress address can use up. Every release is published to PyPI, the images and
GitHub Releases by the same workflow, so PyPI's latest is the images' latest too. The release
notes link points at the GitHub release of that version.

**Through the instance's outbound proxy.** The request goes through `routed_transport`, the
transport every `httpx2` client of ExactDocs uses: `EXACTDOCS_HTTPS_PROXY`, then `HTTPS_PROXY`
and `ALL_PROXY`, `NO_PROXY`, and the CA bundle, as git and the other outbound connections use
them ([Outbound connections](../configuration/outbound.md)). A network that lets nothing out but
its proxy gets the check through it, and an operator who lists `pypi.org` in `NO_PROXY` reaches
it directly. No second proxy setting exists.

**Little is sent, and a failure changes nothing.** The request carries `User-Agent:
ExactDocs/<version>` and the headers every HTTP request carries, nothing about the instance. It
has a 5-second timeout. A failure (no answer, an error status, a body without a version) is logged
once at `INFO`, keeps the last answer, and waits a day like a success.

**Operators only, and not on `/api/health`.** The report sits at
`GET /api/v1/instance/release-check`, which needs an operator's session. `/api/health` stays the
unauthenticated probe it was: resolving a session there would make liveness wait for the database
on every browser poll, which #298 took out. The web UI's banner reads the new route, alongside
`/api/health`, for operators only. A dismissed release stays dismissed in that browser until a
newer one appears.

## Consequences

- An operator has to switch the check on to get the banner; the docs and *Overview* say so.
- Several processes starting at once on a fresh database can each ask once before the first
  answer is stored.
- `exactdocs --version` does not report the latest release: it opens no database and makes no
  request.
