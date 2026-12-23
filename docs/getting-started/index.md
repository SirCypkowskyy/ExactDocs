# Getting started

!!! abstract "TL;DR"
    - Start the server with one `docker run` or `uvx exactdocs serve`, then open
      <http://localhost:3000>. Linux and macOS run it natively; on Windows, use Docker or WSL2.
    - Until the first admin account exists, every `/api/v1` request gets `403 setup_required`.
      Create the admin on the setup page, with `exactdocs admin create`, or over the API.
    - Add a library from a git URL, a ref and the paths to import. The import runs as a background
      job, and no model or API key is needed.
    - `exactdocs login <url>`, then `exactdocs config --client <name>`, prints the MCP snippet for
      your agent.

This page takes you from nothing to an agent that answers from your own docs:

1. [start the server](#start-the-server)
2. [create the first account](#create-the-first-admin)
3. [import a library](#add-your-first-library)
4. [connect an MCP client](#connect-an-agent)

The [next steps](#next-steps) cover the command line, private repositories, declaring libraries in
a file, keeping branch versions fresh, adding more accounts and signing in through an identity
provider.

<!-- videos: setup -->

<div class="xd-video">
<iframe src="https://www.youtube-nocookie.com/embed/FT3bkMlIAno" title="Video: Setup" loading="lazy" allowfullscreen></iframe>
</div>

[Watch "Setup" on YouTube](https://www.youtube.com/watch?v=FT3bkMlIAno). The voice is AI-generated.

<!-- videos: end -->

## Start the server

=== "Docker"

    ```bash
    docker run -d --name exactdocs -p 3000:3000 -v exactdocs-data:/data \
      ghcr.io/sircypkowskyy/exactdocs:latest
    ```

=== "uvx"

    ```bash
    uvx exactdocs serve
    ```

Then open <http://localhost:3000>.

What `uvx exactdocs serve` needs:

- `git` on your `PATH`: it refuses to start without it, because imports run `git`.
- Python 3.14, which `uv` fetches if it is missing.
- SQLite 3.35 or newer. uv's Python and the Docker image both have it, and ExactDocs refuses to
  start on an older one.

An agent that only reads an existing database can use `uvx exactdocs serve --stdio`, which needs
neither `git` nor a port (see [stdio](../mcp/connect.md#without-a-network-port-stdio)).

### Supported platforms

| Platform | How to run it |
|---|---|
| Linux | Docker or `uvx`. CI tests here. |
| macOS | Docker or `uvx`. |
| Windows | Docker Desktop, or `uvx` inside WSL2. |

Native Windows is not supported: the server locks files with `fcntl` and stops `git` with
`os.killpg`, and Python on Windows has neither. There `exactdocs` exits with a message that points to
this section.

macOS's default APFS volume and the Windows drives WSL2 mounts under `/mnt` are case-insensitive,
so two paths in a repository that differ only in case (`README.md` and `readme.md`) can't both be
imported there ([#773](https://github.com/SirCypkowskyy/ExactDocs/issues/773)). A Docker named
volume and WSL2's own Linux filesystem are case-sensitive. In WSL2, keep `EXACTDOCS_DATA_DIR` on
the Linux side, as the default `~/.local/share/exactdocs` is, and not under `/mnt/c`.

!!! tip "Image variants"
    The image comes in three variants. All of them run plain BM25 search until you configure a
    model; [Deployment](../deployment/index.md#image-variants) explains which one to pick.

## Create the first admin

A fresh instance does nothing but offer its setup: until the first admin account exists, every
`/api/v1` request is refused with `403 setup_required`. Create the admin on the setup page at
<http://localhost:3000>, from the command line or over the API:

=== "Docker"

    ```bash
    docker exec -it exactdocs exactdocs admin create   # prompts for username and password
    ```

=== "uvx"

    ```bash
    uvx exactdocs admin create
    ```

=== "REST API"

    ```bash
    # the password must be 12 to 1024 characters
    curl -X POST http://localhost:3000/api/v1/setup -H 'content-type: application/json' \
      -d '{"username": "ada", "password": "a long passphrase"}'
    ```

- `admin create` opens the database directly, so it works before the server is up and against the
  same data directory.
- For scripts, `--password-stdin` reads the password from stdin.
- Passwords are stored as argon2id hashes, and at most 4 are checked at once.

<figure class="xd-shot" markdown>

![The Interface tab of the account page with choices for language, theme, text size, font and contrast](../assets/screenshots/account-interface-light.webp#only-light){ loading=lazy }
![The Interface tab of the account page with choices for language, theme, text size, font and contrast](../assets/screenshots/account-interface-dark.webp#only-dark){ loading=lazy }

<figcaption>The <strong>Interface</strong> tab of the account page: language, theme, text size, font and contrast.</figcaption>

</figure>

## Add your first library

<!-- videos: add-library -->

<div class="xd-video">
<iframe src="https://www.youtube-nocookie.com/embed/lTyvRT_RSg0" title="Video: Adding a library and its versions" loading="lazy" allowfullscreen></iframe>
</div>

[Watch "Adding a library and its versions" on YouTube](https://www.youtube.com/watch?v=lTyvRT_RSg0). The voice is AI-generated.

<!-- videos: end -->

In the web UI, choose **Add library** and give:

- a git URL
- a ref (tag, branch or commit)
- the paths to import

**Preview** shows:

- the files that match, as a folder tree with counts
- what the repository's `context7.json` says. Its paths fill the empty path boxes, which you can
  still edit.
- its `previousVersions` as checkboxes. The tags you tick are imported after the library is added.

The import runs as a background job; the UI shows its progress, the files it skipped and any
problems. ExactDocs splits every article at its headings. A branch version is re-synced on demand
and only the files that changed are chunked again.

??? info "What `context7.json` and the logo do"
    A `context7.json` at the repository root pre-fills the library:

    - Added without paths, the library takes its folders and exclusions.
    - Its title and description win over the README's.
    - Its rules come first in every `query-docs` answer.

    The [REST API](../rest-api/libraries/adding.md#context7json) page has the details.

    The import also looks for the project's logo:

    - first an image the root README opens with, whose path or alt text says "logo"
    - else a conventional file such as `logo.svg` or `.github/logo.png`

    ExactDocs keeps a bounded copy (an SVG cleaned of scripts and external references) and serves
    it itself, so showing a library loads nothing from the git host. A library without one has no
    logo, and a logo never fails an import.

<figure class="xd-shot" markdown>

![The Add a library page asking for a repository address, with the steps check repository, choose version, choose files and import](../assets/screenshots/add-library-light.webp#only-light){ loading=lazy }
![The Add a library page asking for a repository address, with the steps check repository, choose version, choose files and import](../assets/screenshots/add-library-dark.webp#only-dark){ loading=lazy }

<figcaption>The <strong>Add a library</strong> page starts with the repository address.</figcaption>

</figure>

<!-- videos: read-search -->

<div class="xd-video">
<iframe src="https://www.youtube-nocookie.com/embed/jkG2OSpWp7I" title="Video: Reading and searching" loading="lazy" allowfullscreen></iframe>
</div>

[Watch "Reading and searching" on YouTube](https://www.youtube.com/watch?v=jkG2OSpWp7I). The voice is AI-generated.

<!-- videos: end -->

## From `docker run` to a searchable library, over REST

CI runs this flow on every change
([`deploy/smoke.sh`](https://github.com/SirCypkowskyy/ExactDocs/blob/develop/deploy/smoke.sh),
`sh` and `curl` only, against a fixture repository).

- It takes well under five minutes and needs no model and no API key.
- The example imports [encode/httpx](https://github.com/encode/httpx) at tag `0.28.1`, so the
  machine needs outbound access to GitHub.[^ci]

```bash
docker run -d --name exactdocs -p 3000:3000 -v exactdocs-data:/data ghcr.io/sircypkowskyy/exactdocs:latest
H='content-type: application/json'; U=http://localhost:3000
curl -X POST $U/api/v1/setup -H "$H" -d '{"username":"ada","password":"a long passphrase"}'    # 1. admin
curl -c jar.txt $U/api/v1/session -H "$H" -d '{"username":"ada","password":"a long passphrase"}' # 2. sign in
curl -b jar.txt $U/api/v1/tokens -H "$H" -d '{"name":"laptop"}'                                  # 3. token (shown once)
curl -b jar.txt $U/api/v1/libraries -H "$H" \
  -d '{"url":"https://github.com/encode/httpx","ref":"0.28.1","include_paths":["docs/"]}'         # 4. add; returns job_id
curl -b jar.txt $U/api/v1/jobs/<job_id>                                                          # 5. until "succeeded"
TOKEN=<token from step 3>; A="authorization: Bearer $TOKEN"   # reads below use the token, as an agent would
curl -H "$A" "$U/api/v1/libraries/encode/httpx/articles?ref=0.28.1"                              # 6. list ...
curl -H "$A" -G "$U/api/v1/libraries/encode/httpx/article" -d ref=0.28.1 -d path=docs/index.md   # ... and read
curl -H "$A" -G "$U/api/v1/libraries/encode/httpx/search" -d ref=0.28.1 -d q=timeout             # 7. search
```

Step 8: point your agent at `http://localhost:3000/mcp` with the token, as described in
[MCP](../mcp/index.md), and call `query-docs` with `libraryId` `/encode/httpx/0.28.1`.

[^ci]: CI itself needs no network for this: it imports a fixture repository served locally.

## Connect an agent

```bash
uvx exactdocs login http://localhost:3000       # once: stores the server's address and a token
uvx exactdocs config --client claude            # claude, claude-desktop, cursor, vscode, codex
uvx exactdocs config --client codex --stdio     # local, read-only, no token
```

`config` prints a snippet to paste into the client's configuration. Without the login, pass the
server's address as `--url` or in `EXACTDOCS_URL`; `--stdio` needs none. [MCP](../mcp/index.md)
covers the snippet, tokens, stdio and every tool.

## Next steps

| Page | What it covers |
|---|---|
| [Command line](cli.md) | Signing in, managing libraries and tokens, `ctx7`-style queries, exit codes |
| [Private repositories](private-repositories.md) | Access tokens and deploy keys, how they are stored, how ExactDocs runs git |
| [Declare and sync libraries](sync.md) | `exactdocs.sources.yaml`, scheduled syncs and webhooks on push |
| [Accounts and sign-in](accounts.md) | Sessions, the sign-in throttle, local users, identity providers, library roles |
