# Private repositories

!!! abstract "TL;DR"
    - A private repository needs an access token (with an https address), a deploy key without a
      passphrase (with an ssh address), or the instance's [GitHub App](#through-a-github-app).
    - On GitHub, prefer the app: it belongs to no person, reads only the repositories it is
      installed on, and ExactDocs stores no secret for the library.
    - Credentials are stored encrypted with `EXACTDOCS_SECRET_KEY`, never returned by the API, never
      logged, and only ever sent to the repository's own host.
    - Sending a credential needs a signed-in session; an API token is refused with 401.
    - Back up with `exactdocs backup`, or keep the secret key outside the data volume: a copy of the
      whole volume holds both the key and the database.

## In the web UI

On the add-library form, tick **This repository is private** and give either:

- an access token, for an https address. Optionally give the user name the host expects
  (`x-token-auth` for Bitbucket).
- a deploy key without a passphrase, for an ssh address. Paste it or choose the key file.

How the form handles it:

- The check, the branch and tag list (`POST /repositories/refs`), the preview and the add all send
  it in the request body.
- The form keeps it in memory only and drops it once the library is added.
- For an ssh address the check shows the server's host-key fingerprint: compare it with the one
  your git host publishes before you add the library.

On a library's settings page, **Add a version** of a private library takes a replacement token or
key. Use it when the stored one can no longer be read (`credentials_required`, after the secret key
changed) or was refused.

## Over REST

Send the credential next to the URL in `POST /api/v1/repositories/check`,
`POST /api/v1/libraries` or `POST /api/v1/libraries/{owner}/{repo}/versions`:

```json
{"url": "https://github.com/acme/docs", "credential": {"kind": "token", "token": "ghp_..."}}
{"url": "git@github.com:acme/docs.git", "credential": {"kind": "ssh_key", "private_key": "-----BEGIN OPENSSH PRIVATE KEY-----\n..."}}
```

With the instance's GitHub App, the credential holds no secret:

```json
{"url": "https://github.com/acme/docs", "credential": {"kind": "github_app"}}
```

`PUT /api/v1/libraries/{owner}/{repo}/credential` with `{"credential": {...}}` replaces the
credential of a library that exists, without importing anything:

- The new one is tried on the repository first. One that cannot read it changes nothing.
- The old one is deleted, and the versions are kept. This is how a library moves from a token or a
  deploy key to the app.

## Through a GitHub App

An operator registers one GitHub App for the instance and installs it on the repositories ExactDocs
should read. ExactDocs then asks GitHub for a token whenever it needs one. Each token expires after
an hour, reads one repository's contents and nothing else, and is never stored.

### Register the app

1. On GitHub, open **Developer settings → GitHub Apps** of the account that owns the repositories,
   and choose **New GitHub App**. Any name and homepage URL will do.
    - For an organization: the organization's **Settings → Developer settings**.
    - For a personal account: your profile picture, then **Settings → Developer settings**.
2. Under **Webhook**, untick **Active**, which is ticked at first and makes GitHub ask for a URL. The
   app receives nothing; pushes still go through a [library's own webhook](../rest-api/sync.md).
3. Under **Repository permissions**, set **Contents** to **Read-only**. Leave everything else as it
   is (GitHub adds *Metadata: Read-only* itself).
4. Under **Where can this GitHub App be installed?**, keep **Only on this account**. Leave the
   redirect URI, the setup URL and the events empty: nobody signs in through this app.
5. Create the app and note its **Client ID** on the **General** page (not the numeric *App ID*).
6. Under **Credentials → Key pairs**, generate a private key. GitHub downloads a `.pem` file and keeps
   no copy. The **Client secrets** tab next to it is for signing people in: leave it empty.
7. Choose **Install App**, then **Only select repositories**, and pick the repositories to read.

### Configure ExactDocs

| Variable | Default | What it does |
|---|---|---|
| `EXACTDOCS_GITHUB_APP__CLIENT_ID` | unset | The app's client ID |
| `EXACTDOCS_GITHUB_APP__PRIVATE_KEY_FILE` | unset | The `.pem` file, read once at start |
| `EXACTDOCS_GITHUB_APP__PRIVATE_KEY` | unset | The `.pem` file's text instead, where line breaks may be written as `\n` |
| `EXACTDOCS_GITHUB_APP__BASE_URL` | `https://github.com` | `https://<host>` of an Enterprise Server, or `https://<name>.ghe.com` |
| `EXACTDOCS_GITHUB_APP__API_URL` | from the base URL | Only when the API is not where GitHub puts it |

In the TOML file the section is `[github_app]`. It may not hold `private_key`. A key that is missing
or cannot be read stops the start, naming the setting.

!!! warning "The private key opens every repository the app is installed on"
    Mount the file from outside the data volume, readable by ExactDocs only, for example as a Docker
    secret. It is never written to the database, a backup or a log.

### Who may use it

- Only an instance admin, signed in with a session, can check, preview or add a repository with the
  app, or switch a library to it. The app may read repositories that the person asking cannot open
  on GitHub.
- Afterwards the library is private like any other. People with a role on it add versions and sync
  within that role, and send no credential.
- The library is bound to GitHub's ID of the repository. It follows a rename, and another repository
  created later under the old name is refused, a public one too: after every read ExactDocs asks
  GitHub where the repository is, and drops what came from another address.

### Replace the key

Generate a second key under **Credentials → Key pairs** of the app, put it in place of the first,
restart ExactDocs, then delete the first key on GitHub. No library has to change.

### When something is wrong

| Error | Meaning |
|---|---|
| `github_app_not_configured` | The instance has no app |
| `github_app_no_access` | The app is not installed on this repository, is suspended, or lacks *Contents: Read-only* |
| `github_app_refused` | GitHub does not accept the key: check the client ID, the key and the server's clock |
| `github_unavailable` | GitHub is unreachable or limits the app's requests; tried again briefly, then try later |

Versions already imported are served whatever happens to the app.

### When a token or a deploy key is the better choice

- The repository is not on GitHub, or not on the GitHub host the app is registered on.
- Someone who is not an instance admin adds a repository they can read themselves.
- You need a single repository and cannot register an app in its organization: use a deploy key.

## How credentials are handled

- Which credential goes with which URL:
    - A token goes with an `https://` URL (`http://` only for localhost).
    - `username` defaults to `x-access-token`, which GitHub and GitLab accept; Bitbucket repository
      tokens use `x-token-auth`.
    - A deploy key, a private key without a passphrase, goes with an SSH URL.
- How it is stored and used:
    - Credentials are stored encrypted with `EXACTDOCS_SECRET_KEY`, never returned by the API and
      never written to logs or error messages.
    - For the GitHub App only GitHub's IDs of the installation and the repository are stored. Its
      tokens are kept in memory, and reach git as any other token does.
    - They reach git through `GIT_ASKPASS` (a token) or a temporary key file named in
      `GIT_SSH_COMMAND` (a key, deleted after each git call), never in the URL or on the command
      line.
    - They are used only for the repository's own host: a redirect to another host fails.
- SSH host keys live in `<data dir>/known_hosts`.
    - GitHub, GitLab and Bitbucket are pinned to their published keys; any other host is trusted on
      first use and remembered.
    - A host whose key changed is refused with `host_key_changed` until you remove its line from
      that file.
    - `POST /api/v1/repositories/check` returns the `host_key_fingerprint` to compare with the one
      the host publishes.
- Where a credential applies:
    - A credential is stored for the library and for the host it was given for. It is never offered
      to another host.
    - A library added again never inherits an earlier one, and removing a library deletes it.
    - Sending a `credential` needs a signed-in session; an API token, such as an MCP client's, is
      refused with 401 for these requests.
- If the secret key is lost or changed, the library's docs stay available and adding a version answers
  `credentials_required`. Send the credential again with the new version request.

!!! warning "Backups and the secret key"
    The generated key file and the database live in the same data volume, so a backup of the whole
    volume holds both and defeats the encryption.

    - Use `exactdocs backup`, which leaves `secret.key` out unless asked (see
      [Backup and restore](../deployment/backup.md)), or keep `EXACTDOCS_SECRET_KEY`
      outside the volume.
    - A key file that others could read is made private again but logged as exposed: rotate it.
    - A symlink, or a file owned by another user, is refused.

## How ExactDocs runs git

ExactDocs reads repositories with the system `git` binary.

- The Docker image includes it. With `uvx` it must be on `PATH`, and `exactdocs serve` refuses to
  start without it.
- Only where that check is skipped, as with `--stdio` (which never imports), is a missing git just
  a warning, and repository checks then answer `git_not_installed`.
- Git 2.30 or newer is recommended; a server without partial-clone support just sends more data.

URLs and fetching:

- URLs may be `https://`, `http://`, `ssh://`, `user@host:path` or `file://`.
- Credentials never go in the URL: such a URL is refused and never echoed or logged.
- `POST /api/v1/repositories/check` runs git with prompts, the user's git config and ssh keys
  switched off, and a 15 s timeout.
- An import fetches only the pinned commit (no history, no unselected files) into a temporary
  folder under the data directory (`work/`), with hooks, submodules and symlinks off.
