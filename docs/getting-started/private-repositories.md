# Private repositories

!!! abstract "TL;DR"
    - A private repository needs an access token (with an https address), a deploy key without a
      passphrase (with an ssh address), or a [GitHub App](#through-a-github-app)
      of the instance.
    - On GitHub, prefer the app: an instance admin [connects it in the web
      UI](#connect-the-app-in-the-web-ui) without a file or a restart. It needs no person's token and
      reads only the repositories it is installed on. Each organization gets an app of its own.
    - Credentials are stored encrypted with `EXACTDOCS_SECRET_KEY`, never returned by the API, never
      logged, and only ever sent to the repository's own host.
    - Sending a credential needs a signed-in session; an API token is refused with 401.
    - Back up with `exactdocs backup`, or keep the secret key outside the data volume: a copy of the
      whole volume holds both the key and the database.

## Through a GitHub App

ExactDocs reads private GitHub repositories with an app that belongs to your account or organization.
It asks GitHub for a token whenever it needs one. Each token expires after an hour, reads one
repository's contents and nothing else, and is never stored.

The app is private: GitHub lets it be installed only on the account that owns it. To read the
repositories of several accounts or organizations, connect an app for each. You never choose between
them: ExactDocs asks GitHub which one is installed on a repository.

There are two places to keep an app, and one of them is enough:

| | [In the web UI](#connect-the-app-in-the-web-ui) | [In the server's configuration](#set-the-app-in-the-configuration) |
|---|---|---|
| Who does it | an instance admin, in the browser | whoever runs the server |
| Where the private key is | in the database, encrypted with `EXACTDOCS_SECRET_KEY` | in a file or variable you provide, never in the database |
| Takes effect | at once, in every server process | after a restart |
| In a [backup](../deployment/backup.md) | yes, encrypted. A backup without the secret key cannot open it: connect the app again | no: keep your own copy, or generate another key on GitHub |

The configuration holds one app at most. The web UI shows it, read-only, beside those connected there.

### Connect the app in the web UI

Open **Admin → GitHub App**, or start [in the add-library form](#with-the-github-app) when you need the
app for a repository there. Only an instance admin, signed in with a session, can do this; an API token
cannot.

To create a new app:

1. Under **Create an app on GitHub**, name the account or organization that owns the repositories.
   Empty means the account you are signed in to on GitHub. Choose **Continue on GitHub**.
2. GitHub asks for the app's name and suggests one after the account, such as `ExactDocs acme`. Names are
   unique across all of GitHub, so it ends in random characters when that one is taken, or when you named
   no account: `ExactDocs 1a2b3c`. Change it if you like, then create the app. You come back to ExactDocs with it connected; there is no key to download. The app
   may only read repository contents, receives no events and is not public.
3. Choose **Install on GitHub**, then **Only select repositories**, and pick the repositories
   to read. Then [add them](#with-the-github-app).

GitHub's answer works once, for an hour, and only in the session that asked for it. When the page says
that nothing was connected, start again, and delete the app GitHub may have created.

To use an app that exists, such as one on GitHub Enterprise:

1. If you have none yet, [register it by hand](#register-an-app-by-hand).
2. Under **Use an app you already have**, enter its client ID, choose the `.pem` file of its private key,
   and change **GitHub address** if it is not on github.com.
3. Choose **Connect app**. The key is tried on GitHub first; one that is refused changes nothing.

For the repositories of another account, choose **Connect another app**. The apps before it stay, and so
do their libraries.

The page lists the apps by account, personal ones and organizations apart. Under each app are the
repositories it reads, as GitHub has them now:

- **Add as a library** opens the add form for a repository, and **Open library** the library it is already.
- **Add or remove on GitHub** opens the app's page there, where its repositories are chosen. ExactDocs
  cannot do that itself: the app would need a permission to widen its own access. When you come back, the
  list is up to date.

The add form can search the same repositories, of all apps at once: **Or pick one that your GitHub App
reads**, under the address. It fills in the address, and ticks **This repository is private** for a private
one. It is a shortcut: any address can still be typed or pasted, and an account with more than 1,000
repositories shows only the first 1,000 GitHub lists.

Each app is removed on its own. Before that the page says how many libraries are read with the app. They
stop syncing until an app that is installed on their repositories is connected, or they get an access
token ([**Add a version**](#adding-a-private-library-in-the-web-ui) takes one), and the libraries list shows them with **No access** instead of **Synced**. The versions already
imported stay available. The app itself stays on GitHub: once it is removed
here, the same dialog leads to the page where you can delete it there too, with **Delete on GitHub**.

!!! warning "The private key opens every repository the app is installed on"
    It is stored encrypted, and no page, answer or log shows it. Whoever has both the database and
    the secret key can still open it, so keep `EXACTDOCS_SECRET_KEY` outside the data volume
    (see [Backups and the secret key](#how-credentials-are-handled)). When the secret key is lost or
    changed without a [rotation](../configuration/advanced.md#rotating-the-secret-key), the page says that
    the stored apps can't be read: connect them again.

### Set the app in the configuration

For people who keep secrets outside the database. [Register the app by hand](#register-an-app-by-hand),
then set:

| Variable | Default | What it does |
|---|---|---|
| `EXACTDOCS_GITHUB_APP__CLIENT_ID` | unset | The app's client ID |
| `EXACTDOCS_GITHUB_APP__PRIVATE_KEY_FILE` | unset | The `.pem` file, read once at start |
| `EXACTDOCS_GITHUB_APP__PRIVATE_KEY` | unset | The `.pem` file's text instead, where line breaks may be written as `\n` |
| `EXACTDOCS_GITHUB_APP__BASE_URL` | `https://github.com` | `https://<host>` of an Enterprise Server, or `https://<name>.ghe.com` |
| `EXACTDOCS_GITHUB_APP__API_URL` | from the base URL | Only when the API is not where GitHub puts it |

In the TOML file the section is `[github_app]`. It may not hold `private_key`. A key that is missing
or cannot be read stops the start, naming the setting.

Mount the file from outside the data volume, readable by ExactDocs only, for example as a Docker
secret. A key given this way is never written to the database, a backup or a log.

### Register an app by hand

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

### Who may use it

- Only an instance admin, signed in with a session, can check, preview or add a repository with an
  app, switch a library to it, or see the choice in the web UI. An app may read repositories that the
  person asking cannot open on GitHub.
- Afterwards the library is private like any other. People with a role on it add versions and sync
  within that role, and send no credential.
- A library follows its repository, not one app: when its app is replaced by another that is installed
  there, it goes on with that one.
- The library is bound to GitHub's ID of the repository. It follows a rename, and another repository
  created later under the old name is refused, a public one too: after every read ExactDocs asks
  GitHub where the repository is, and drops what came from another address.

### Replace the key

Generate a second key under **Credentials → Key pairs** of the app and give it to ExactDocs:

- for an app connected in the web UI, choose **Connect another app** and enter the same client ID with
  the new key;
- for an app in the configuration, put it in place of the first and restart ExactDocs.

Then delete the first key on GitHub. No library has to change.

### When something is wrong

| Error | Meaning |
|---|---|
| `github_app_not_configured` | The instance has no app |
| `github_app_no_access` | No app is installed on this repository, or the one that is lacks *Contents: Read-only*. The web UI links to the installation page of the app that belongs to the repository's owner |
| `github_app_suspended` | The app is installed there, but someone suspended it on GitHub: unsuspend it. The web UI links to the page where that is done |
| `github_app_gone` | The app was deleted on GitHub: connect another one. The add form offers it on the spot |
| `github_app_refused` | GitHub does not accept the key: check the client ID, the key and the server's clock |
| `github_app_unreadable` | The apps connected in the web UI cannot be read with the current secret key: connect them again |
| `github_unavailable` | GitHub is unreachable or limits the app's requests; tried again briefly, then try later |

Versions already imported are served whatever happens to an app.

### When a token or a deploy key is the better choice

- The repository is not on GitHub, or not on a GitHub host an app is registered on.
- Someone who is not an instance admin adds a repository they can read themselves.
- You need a single repository and cannot register an app in its organization: use a deploy key.

## Adding a private library in the web UI

On the add-library form, tick **This repository is private**. Then either choose the
[GitHub App](#with-the-github-app), when the form offers it, or give:

- an access token, for an https address. Optionally give the user name the host expects
  (`x-token-auth` for Bitbucket).
- a deploy key without a passphrase, for an ssh address. Paste it or choose the key file.

How the form handles it:

- The check, the branch and tag list (`POST /repositories/refs`), the preview and the add all send
  the token or key in the request body.
- The form keeps it in memory only and drops it once the library is added.
- For an ssh address the check shows the server's host-key fingerprint: compare it with the one
  your git host publishes before you add the library.

On a library's settings page:

- **Repository access** says what the library is read with: the GitHub App, an access token or a
  deploy key. It never shows the token or key.
- **Add a version** of a private library takes a replacement token or key. Use it when the stored one
  can no longer be read (`credentials_required`, after the secret key changed) or was refused. A
  library read with the GitHub App needs none. When no app can read it any more, the form links to
  the page where the app is installed, and **Use an access token instead** opens the box.

### With the GitHub App

For an instance admin and an `https://` address on GitHub, such as `https://github.com/acme/docs`, the
form shows two ways side by side under **How ExactDocs reads it**: **GitHub App** and **Access token**.
The app is selected once the instance has one on that GitHub. Before that the token is, and GitHub is
asked nothing until you choose the app.

Under **GitHub App**, three steps lead to the repository: connect the app, install it, check. The form
asks GitHub how far you are, for the address you typed, and again whenever you come back from GitHub. An
app that was uninstalled, suspended or deleted there is noticed at once.

1. **Connect the app.** Ticked when the instance has an app of the repository's owner. If not, or when
   GitHub no longer has that app, the form connects one right there:
    - Choose **Continue on GitHub**. The owner of the repository is filled in; for a
      personal account, be signed in to GitHub as its owner. Confirm the app, and you come back to the form with the
      address you typed.
    - Or choose **I already have an app** and give its client ID and private key.
2. **Install it.** Ticked when the app is installed on this repository. If not, **Install on GitHub**
   opens the app's installation page in a new tab. Install it there and come back: the form keeps what
   you typed. For an app someone suspended there, the button is **Unsuspend on GitHub**.
3. **Check.** Choose **Check repository**.

You can switch to **Access token** at any time. Everyone else, and every other address, gets the box for a
token or a key. The first app on a GitHub other than github.com is connected on
[its own page](#connect-the-app-in-the-web-ui): until then, nothing says that the address is a GitHub.

To move a library that has a token or a deploy key to the app, an instance admin chooses **Use the
GitHub App…** under **Repository access** in its settings. The app is tried on the repository first;
then the stored token or key is deleted, and the versions are kept.

When no app reads a library's repository any more, also when the app was only uninstalled or suspended on
GitHub, its **Repository access** says so without waiting for a sync to fail, and shows an
instance admin the same steps, ending with **Re-sync now**: connect an app, install it, sync. GitHub leads
back to the library after each. The libraries list (**No access**), **Re-sync**, and the add form when
the repository is added again all link there. Everyone else sees what is wrong and that an admin can fix it.
The versions stay available meanwhile.

## Over REST

Send the credential next to the URL in `POST /api/v1/repositories/check`,
`POST /api/v1/libraries` or `POST /api/v1/libraries/{owner}/{repo}/versions`:

```json
{"url": "https://github.com/acme/docs", "credential": {"kind": "token", "token": "ghp_..."}}
{"url": "git@github.com:acme/docs.git", "credential": {"kind": "ssh_key", "private_key": "-----BEGIN OPENSSH PRIVATE KEY-----\n..."}}
```

With a GitHub App, the credential holds no secret, and names no app:

```json
{"url": "https://github.com/acme/docs", "credential": {"kind": "github_app"}}
```

`PUT /api/v1/libraries/{owner}/{repo}/credential` with `{"credential": {...}}` replaces the
credential of a library that exists, without importing anything:

- The new one is tried on the repository first. One that cannot read it changes nothing.
- The old one is deleted, and the versions are kept. This is how a library moves from a token or a
  deploy key to the app.

## How credentials are handled

- Which credential goes with which URL:
    - A token goes with an `https://` URL (`http://` only for localhost).
    - `username` defaults to `x-access-token`, which GitHub and GitLab accept; Bitbucket repository
      tokens use `x-token-auth`.
    - A deploy key, a private key without a passphrase, goes with an SSH URL.
- How it is stored and used:
    - Credentials are stored encrypted with `EXACTDOCS_SECRET_KEY`, never returned by the API and
      never written to logs or error messages.
    - For a library read with a GitHub App only the app's client ID and GitHub's IDs of the installation
      and the repository are stored. The app's tokens are kept in memory, and reach git as any other
      token does. The app itself is stored encrypted only when it was
      [connected in the web UI](#connect-the-app-in-the-web-ui).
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
