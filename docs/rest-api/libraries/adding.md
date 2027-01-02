# Adding libraries and versions

!!! abstract "TL;DR"
    - `POST /libraries` validates first, stores the library with its selection and queues an
      `import` job; the library has no versions until that import has run.
    - A ref is a tag (which wins over a branch of the same name), a branch, a full or short commit
      SHA, or omitted for the default branch; no `include_paths` means every Markdown,
      reStructuredText and AsciiDoc file, and an exclusion always wins.
    - `POST /repositories/preview` is a dry run that stores nothing; at most two run at once, and a
      third gets 429 `preview_busy`.
    - A `credential` is accepted only on a signed-in session, stored encrypted and never returned.
    - A root `context7.json` sets paths when none are sent, and its title and description win over
      the README; `POST /libraries/{owner}/{repo}/versions` adds a version with the library's own
      settings.

## Adding a library

`POST /libraries` with `{"url", "library_id"?, "ref"?, "include_paths"?, "exclude_paths"?}`
validates everything first, then stores the library with its selection and queues an `import`
job.

It answers 201 with:

- `library_id`
- `ref`, and `ref_kind` (`tag`, `branch` or `commit`)
- `commit_sha`
- `job_id`
- a `Location` header with the library

`ref` is one of:

- a tag; a tag wins over a branch of the same name
- a branch
- a full or short (7+ characters) commit SHA that is the tip of a branch or tag
- omitted: the default branch

| Error | When |
|---|---|
| 422 `unknown_ref` | a ref that is not found |
| 422 `ambiguous_ref` | a short SHA that starts two commits |
| 422 `invalid_path_pattern` | a bad pattern |
| 409 `library_id_taken` | a taken ID ([Errors](../errors.md#taken-ids)) |

The library has no versions until its import has run; the job records the pinned ref and commit.

### Path patterns

Patterns are repo-relative and case-sensitive, never absolute or with `..`.

| Pattern | Means |
|---|---|
| `docs/` | a folder |
| `docs/**`, `*.md`, `?`, `{a,b}` | globs |
| no `*`, `?` or `{` | a path: a file, or a folder and everything below it,<br/>with or without a trailing `/` |
| `[` | a plain character (no character classes),<br/>so `app/[locale]` is a folder |

- No `include_paths` means every `.md`, `.mdx`, `.rst`, `.adoc` and `.asciidoc` file. A `.txt` file
  is an article only when an `include_paths` entry names `.txt`; no other file ever is.
- An exclusion always wins.

### Looking at a repository first

=== "`GET /repositories/refs?url=`"

    Lists `default_branch`, `branches` and `tags` (name and `commit_sha`, sorted), 1000 of each at
    most, with `truncated` set when more exist.

=== "`POST /repositories/refs`"

    Body `url`, optional `credential`. Gives the same answer for a private repository. The
    credential travels in the body, never in a URL, and is not stored.
    With a GitHub App, `library` names the library that comes from `url`: the refs are then those of
    the repository it is read from, also when that one was renamed.

=== "`POST /repositories/preview`"

    Body `url`, optional `ref`, `include_paths`, `exclude_paths`, `credential`. A dry run:

    - It fetches the commit and its trees only (`--filter=blob:none`, depth 1, no checkout).
      Git's process limits, and the fetch deadline and size watchdog, apply.
    - It also fetches the root `context7.json` alone (see [below](#context7json): a second
      blob-less fetch under a preview slot).
    - It answers `ref`, `ref_kind`, `commit_sha`, `files` (sorted, 1000 at most), `total`,
      `truncated`, `include_paths`, `exclude_paths`, `context7` and `context7_warning`.
    - The same selection rules as the import decide, so nothing is stored.
    - Sizes are not included: they would need the blobs.

    Errors are those of adding a library, plus 422 `commit_unavailable`, and 422
    `repository_too_large` when the fetch or the tree listing is too large. Its message names
    the limit and the setting that raises it (`EXACTDOCS_MAX_TREE_LISTING_BYTES`,
    `EXACTDOCS_MAX_FETCH_FILES` or `EXACTDOCS_MAX_FETCH_BYTES`, see
    [Server and imports](../../configuration/server.md#server-and-imports)).

    It does a real fetch of the commit's trees, so it is slower than `/repositories/check`. At
    most two run at once, and a third waits a few seconds, then gets 429 `preview_busy` with a
    `Retry-After` header (seconds).

!!! warning
    - Paths are untrusted text; render them as text.
    - Like `/repositories/check`, all of them accept `file://`, localhost and private addresses
      (see SECURITY.md).

## Private repositories

A `credential`, `{"kind": "token", ...}`, `{"kind": "ssh_key", ...}` or `{"kind": "github_app"}`, is
accepted by:

- `POST /repositories/check`
- `POST /repositories/refs`
- `POST /repositories/preview`
- `POST /libraries`
- `POST /libraries/{owner}/{repo}/versions`
- `PUT /libraries/{owner}/{repo}/credential`, which only replaces it: the new one must read the
  repository, the old one is deleted, and versions are kept

Only on a signed-in session: an API token gets 401. `github_app` is for instance admins: anyone else
gets 403, whatever the repository. See
[Through a GitHub App](../../getting-started/private-repositories.md#through-a-github-app), also for
its error codes.

- It is stored encrypted for that library and its host, and never returned.
- A deploy key keeps its line breaks (`\n` in JSON). One sent on a single line, or with a
  passphrase, is 422 `invalid_credential` with a sentence saying so.
- `GET /libraries/{owner}/{repo}/access` answers `private`, whether the library has a stored
  credential, and `credential`, its kind: `token`, `ssh_key` or `github_app`. The kind is null for a
  library without one, and for one that can no longer be read with the current secret key.

### The GitHub Apps

`github_app` reads with one of the instance's apps: the one that is installed on the repository. A
private app is installed only on the account that owns it, so an instance has one for each account whose
repositories it reads. These endpoints list the apps and change them. All but the last are for instance
admins on a signed-in session: an API token gets 401, anyone else 403.

- `GET /github-apps` answers `{"apps": [...]}` without asking GitHub, the app of the configuration first.
  No answer ever holds a key. Of each app:
    - `client_id`, which names it here, and `origin`: `configuration`, which is read-only, or `web_ui`.
    - `base_url`: the GitHub whose repositories it reads, null when it is `unreadable`.
    - `name`, `page`, `owner`, the account it belongs to, and `organization`, whether that account is an
      organization. They are null for the app of the configuration.
    - `unreadable`: true when it does not open with the current secret key.
    - `libraries`: how many libraries are read with it. A library whose app was removed counts for
      the other apps of the account in its ID, because they may read it now.
- `PUT /github-apps` with `{"client_id", "private_key", "base_url"?}` connects an app that exists, or
  gives a connected one a new key. The key is tried on GitHub first. It answers with every app.
- `POST /github-apps/setups` with `{"return_url", "account"?, "organization"?, "base_url"?}` begins creating one from
  a [manifest](https://docs.github.com/en/apps/sharing-github-apps/registering-a-github-app-from-a-manifest).
    - `account` will own the app, a person or an organization, and the app is named after it. Without it,
      the account signed in on GitHub owns it. `organization` says which of the two it is; GitHub is asked
      when you leave it out.
    - It answers `{"action", "manifest"}`: the browser posts a form with the field `manifest`, written as
      JSON, to `action`.
    - GitHub sends the browser to `return_url` with `code` and `state`.
- `POST /github-apps/setups/finish` with `{"code", "state"}` connects the app GitHub created, and answers
  with every app. It works once, within an hour, in the session that began it.
- `DELETE /github-apps/{client_id}` forgets an app and its key. It stays on GitHub.
- `POST /github-apps/installation` with `{"url"}` asks GitHub which app that repository can be read with
  now:
    - `installed`, and `app` with its installation `page`: the app installed there, or else the one that
      belongs to the repository's owner.
    - `suspended`: `app` is installed there, but someone suspended it on GitHub, so it reads nothing;
      `installed` is false then, and `page` is where it is unsuspended.
    - With `library` beside `url`, GitHub is asked about the repository that library is read from, also
      when it was renamed and another one has its address now.
    - 422 `github_unavailable` only when GitHub did not answer about an app that may read the
      repository, and no other reads it.
    - Without an `app` a new one is needed. `lost` and `lost_because` (`deleted` or `refused`) then name
      the owner's app that stopped working. `unreadable`, without `lost`, means that the server's
      secret key has changed, so its apps have to be connected again. `organization` says whether the owner is an
      organization, null when GitHub did not say.
- `GET /github-apps/{client_id}/repositories` asks GitHub what an app reads now:
    - `install_page`: where people install the app.
    - `installations`: the accounts it is installed on, none before it is installed. Of each: `account`;
      `page`, where its owner adds and removes repositories; `every_repository`, whether it reads all of
      them; `suspended`; `total`; and up to 1,000 `repositories`, each with its `name`, `url`,
      whether it is `private`, and the `library` that comes from it, if any.
- `GET /libraries/{owner}/{repo}/access/installation-page` answers `{"url", "installed", "suspended"}`
  to anyone who may read the library: the page on GitHub where the app the library is, or can be, read with
  is installed, and whether it is installed on the repository now. While it is `suspended` there,
  `installed` is false and `url` is where it is unsuspended. 422
  `github_app_no_access` when no app fits.

No endpoint changes which repositories an app reads: GitHub would want a permission for that which lets
the app widen its own access.

| Status | `error` | When |
|---|---|---|
| 409 | `github_app_read_only` | a change of the app the configuration sets |
| 422 | `invalid_github_app` | the key is not one, the address is not a GitHub's, or `return_url` is not a web address |
| 422 | `github_app_setup_failed` | the `state` is unknown, used, too old or another session's, or GitHub refuses the `code` |
| 422 | `github_app_not_configured`, `github_app_unreadable`, `github_app_gone`, `github_app_refused`, `github_unavailable` | see [When something is wrong](../../getting-started/private-repositories.md#when-something-is-wrong) |

## `context7.json`

A repository's root `context7.json` (LIB-06) is read when a library is added or previewed, and
again by every import.

### Reading it

- For an add or a preview, only that one file of the pinned commit is read: its tree entry, then
  its blob.
- Reading it for an add or a preview uses a preview slot, never an import's, and waits for one
  only as long as a preview does.
- When every slot stays busy:
    - an add sent without paths answers 429 `preview_busy` (with `Retry-After`) before anything is
      stored, because the file would decide the library's paths for good
    - a preview, or an add with paths, goes on with a warning instead

### Keys

Used keys: `projectTitle`, `description`, `folders`, `excludeFolders`, `excludeFiles`, `rules`,
`previousVersions`. Others (`$schema`, `url`, ...) are ignored.

### Paths

Sent without `include_paths` and `exclude_paths`, `POST /libraries` and
`POST /repositories/preview` apply its folders and exclusions:

- A folder is that path and all below it. `.` is the whole repository; a leading `./` or `/`
  means the root.
- An excluded folder or file given by its bare name (`archive`, `CHANGELOG.md`) is excluded
  wherever it is; one with a `/` (`./docs/internal`) only at that path.
- Globs are taken as patterns.

Paths a user sends win. To import every article and ignore the file's paths, send
`"include_paths": ["**"]`. The library keeps the paths it was created with for every later
version, until they are edited with `PUT /libraries/{owner}/{repo}/settings`.

### Title, description and rules

- The default version's `projectTitle` and `description` win over its README; a user's edit wins
  over both.
- Its `rules` (at most 20 distinct ones of at most 500 characters) are stored on the library
  (`rules` in `GET /libraries/{owner}/{repo}`).
    - They come first in every `query-docs` answer, under a heading that marks them as untrusted
      repository text.
    - They take at most a quarter of the size budget: whole rules, from the first one on, until
      one does not fit.
    - They are the default version's rules: `query-docs` for `/owner/repo/<ref>` shows them too,
      not that version's.

### In the responses

Both responses carry:

- `include_paths` and `exclude_paths` (what is applied)
- `context7`: the parsed file, with its paths translated, its `rules`, `previous_versions`
  (`tag`, `title`) to offer for import with `POST /libraries/{owner}/{repo}/versions`, and `notes`
- `context7_warning`

Problems with the file:

- A `previousVersions` entry whose tag git would not accept as a ref name (`--upload-pack=x`,
  `a..b`) is left out and named in `notes`. The rest of the file still applies.
- A file that is not a JSON object of the right types, larger than 64 KiB, or that cannot be read
  is ignored: `context7` is null and `context7_warning` says why.
- An import lists both kinds as `context7` problems of its job (the import goes on).

!!! warning
    All of it is untrusted repository text.

## Adding a version

`POST /libraries/{owner}/{repo}/versions` with `{"ref"}` imports another version of an existing
library with the library's own include/exclude paths and tag rules (and chunking), so versions
stay comparable.

- The ref is resolved like when adding a library (tag over branch, full or short SHA).
- It answers 202 Accepted with the same body as adding a library (`library_id` is the existing
  library) and `Location: /api/v1/jobs/{job_id}`, the import job to poll. The version exists once
  its import has run.
- The default version is computed from the versions, so it moves when the import finishes:
    - a newer stable tag takes it
    - a branch does not take it from a release
    - a pinned default does not move

| Error | When |
|---|---|
| 404 `not_found` | unknown library |
| 422 `unknown_ref` / `ambiguous_ref` | as when adding a library;<br/>also 422 for a malformed library ID |
| 409 `version_exists` | the library already has that ref;<br/>re-importing is a sync, not this call |
| 409 `version_importing` | an import of that ref is queued or running[^atomic] |
| 409 `commit_already_imported` | a commit SHA that is already a version under another ref,<br/>named in the message |

[^atomic]: Enforced atomically, so two simultaneous requests queue one import.

A tag and a branch at the same commit stay two versions.

<figure class="xd-shot" markdown>

![The Add a version form in a library's settings, with a branch or tag picker above the table of imported versions](../../assets/screenshots/add-version-light.webp#only-light){ loading=lazy }
![The Add a version form in a library's settings, with a branch or tag picker above the table of imported versions](../../assets/screenshots/add-version-dark.webp#only-dark){ loading=lazy }

<figcaption>Adding a version from a library's settings in the web UI.</figcaption>

</figure>
