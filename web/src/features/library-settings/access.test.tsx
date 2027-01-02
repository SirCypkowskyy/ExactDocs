import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { HttpError } from "@/shared/lib/http";
import { resetPreferences, setPreferences } from "@/shared/lib/preferences";
import { TestRouter } from "@/shared/lib/test-router";
import { LibrarySettingsPage } from "./index";
import { appLostAccess } from "./model/access";
import { explainAddVersion, explainReimport, explainSync } from "./model/explain";
import type { JobList } from "./model/settings";

const SHA = "a1b2c3d4e5f60718293a4b5c6d7e8f9012345678";
const HTTPS = "https://github.com/acme/docs";
const INSTALL = "https://github.com/apps/docs-reader/installations/new";
const APP = { kind: "github_app" };
type Kind = "token" | "ssh_key" | "github_app" | null;

const libraryAt = (source_url: string) => ({
  id: "/acme/docs",
  title: "Docs",
  description: "",
  source_url,
  host: "github",
  default_branch: "main",
  settings: { include_paths: [], exclude_paths: [], tag_rules: [], chunking: {} },
  default_version: "main",
  versions: [
    {
      ref: "main",
      kind: "branch",
      commit_sha: SHA,
      imported_at: "2026-11-01T10:00:00Z",
      is_default: true,
      articles: 1,
      chunks: 1,
      embedded_chunks: 0,
    },
  ],
});

const job = (over: object) => ({ kind: "refresh", version: "main", error_code: null, ...over });
const LOST = job({ state: "failed", error_code: "github_app_no_access" });

type Reply = { status: number; body: unknown };
const refusal = (error: string): Reply => ({
  status: 422,
  body: { error, detail: "server words", fields: [], close_matches: [] },
});

/** A library read with `kind`, on an instance whose app is on github.com. */
function serve({
  kind = "token",
  isPrivate = true,
  app = "https://github.com",
  jobs = [],
  replace,
  refs,
  sync,
  version,
  page = () => ({ status: 200, body: { url: INSTALL, installed: true } }),
}: {
  kind?: Kind;
  isPrivate?: boolean;
  app?: string | null;
  jobs?: object[];
  replace?: () => Reply;
  refs?: () => Reply;
  sync?: () => Reply;
  version?: (body: { credential?: unknown }) => Reply | undefined;
  page?: () => Reply;
} = {}) {
  let stored = kind;
  const calls: { method: string; url: string; body: unknown }[] = [];
  const answer = (method: string, url: string, body: never): Reply => {
    const ok = (body: unknown) => ({ status: 200, body });
    if (url.endsWith("/access/installation-page")) return page();
    if (url.endsWith("/v1/github-apps")) {
      return ok({ apps: app ? [{ base_url: app }] : [] });
    }
    if (url.endsWith("/access")) return ok({ private: isPrivate, credential: stored });
    if (url.includes("/jobs?")) return ok({ jobs, next_cursor: null, total: jobs.length });
    if (method === "PUT" && url.endsWith("/credential")) {
      const reply = replace?.() ?? ok({ private: true, credential: "github_app" });
      if (reply.status === 200) stored = "github_app";
      return reply;
    }
    if (method === "POST" && url.endsWith("/sync") && sync) return sync();
    if (url.includes("/v1/repositories/refs")) {
      const tags = [{ name: "v2.0.0", commit_sha: SHA }];
      return refs?.() ?? ok({ default_branch: "main", branches: [], tags, truncated: false });
    }
    if (method === "POST" && url.endsWith("/versions")) {
      const refused = version?.(body);
      if (refused) return refused;
      const ids = { library_id: "/acme/docs", ref: "v2.0.0", ref_kind: "tag" };
      return { status: 202, body: { ...ids, commit_sha: SHA, job_id: "j9" } };
    }
    return { status: 404, body: {} };
  };
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init?: RequestInit) => {
      const method = init?.method ?? "GET";
      const body = init?.body ? JSON.parse(String(init.body)) : undefined;
      calls.push({ method, url, body });
      const reply = answer(method, url, body as never);
      return Response.json(reply.body, { status: reply.status });
    }),
  );
  return calls;
}

const views = {
  Import: ({ added }: { added: { ref: string } }) => <p>Importing {added.ref}</p>,
  Line: () => null,
  Preview: () => null,
};

function renderPage({ operator = true, url = HTTPS } = {}) {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={queryClient}>
      <TestRouter
        pages={{
          "/": () => null,
          "/libraries/$owner/$repo/settings": () => (
            <LibrarySettingsPage
              owner="acme"
              repo="docs"
              library={libraryAt(url) as never}
              jobs={views}
              operator={operator}
              restoreAccess={({ lost, refusals, synced, onResync }) => (
                <>
                  <p>Lost: {String(lost)}</p>
                  <p>Refusals: {refusals}</p>
                  <p>Synced: {synced}</p>
                  <button type="button" onClick={onResync}>
                    Sync it
                  </button>
                </>
              )}
            />
          ),
        }}
        start="/libraries/acme/docs/settings"
      />
    </QueryClientProvider>,
  );
}

const section = async () =>
  within(await screen.findByRole("region", { name: "Repository access" }));
const SWITCH = "Use the GitHub App…";

afterEach(() => {
  vi.unstubAllGlobals();
  resetPreferences();
  localStorage.clear();
});

describe("what a library is read with", () => {
  it.each([
    ["github_app", /^Read with the GitHub App/],
    ["token", /^Read with an access token/],
    ["ssh_key", /^Read with a deploy key/],
    [null, /can't be read any more/],
  ] as const)("says it for %s", async (kind, words) => {
    serve({ kind });
    renderPage({ operator: false });
    expect(await (await section()).findByText(words)).toBeInTheDocument();
  });

  it("says that a public repository needs nothing, and offers no switch", async () => {
    serve({ kind: null, isPrivate: false });
    renderPage();
    const access = await section();
    expect(await access.findByText(/repository is public/)).toBeInTheDocument();
    expect(access.queryByRole("button")).toBeNull();
  });
});

describe("switching a library to the GitHub App", () => {
  it("warns that the token is deleted, then switches and says so", async () => {
    const calls = serve();
    renderPage();
    const access = await section();
    await userEvent.click(await access.findByRole("button", { name: SWITCH }));
    const dialog = await screen.findByRole("alertdialog", { name: /with the GitHub App\?$/ });
    expect(dialog).toHaveAccessibleDescription(/access token stored .* will be deleted/);
    expect(calls.some((c) => c.method === "PUT")).toBe(false);

    const counted = () => calls.filter((c) => c.url.endsWith("/v1/github-apps")).length;
    const before = counted();
    await userEvent.click(within(dialog).getByRole("button", { name: "Use the GitHub App" }));
    expect(await access.findByText(/^Read with the GitHub App/)).toBeInTheDocument();
    await waitFor(() => expect(counted()).toBe(before + 1)); // it counts one more library
    expect(calls.filter((c) => c.method === "PUT")).toEqual([
      {
        method: "PUT",
        url: "/api/v1/libraries/acme/docs/credential",
        body: { credential: APP },
      },
    ]);
    await waitFor(() => expect(screen.queryByRole("alertdialog")).toBeNull());
    expect(access.queryByRole("button", { name: SWITCH })).toBeNull();
    expect(screen.getByRole("heading", { name: "Repository access" })).toHaveFocus();
  });

  it("changes nothing when it is cancelled", async () => {
    const calls = serve({ kind: "ssh_key" });
    renderPage({ url: "git@github.com:acme/docs.git" });
    const access = await section();
    await userEvent.click(await access.findByRole("button", { name: SWITCH }));
    const dialog = await screen.findByRole("alertdialog");
    expect(dialog).toHaveAccessibleDescription(/deploy key stored .* will be deleted/);
    await userEvent.keyboard("{Escape}");
    await waitFor(() => expect(screen.queryByRole("alertdialog")).toBeNull());
    expect(access.getByRole("button", { name: SWITCH })).toHaveFocus();
    expect(calls.some((c) => c.method === "PUT")).toBe(false);
  });

  it("keeps the token when the app has no access, and links to its installation page", async () => {
    serve({ replace: () => refusal("github_app_no_access") });
    renderPage();
    const access = await section();
    await userEvent.click(await access.findByRole("button", { name: SWITCH }));
    const dialog = within(await screen.findByRole("alertdialog"));
    await userEvent.click(dialog.getByRole("button", { name: "Use the GitHub App" }));
    expect(await dialog.findByText(/has no access to this repository/)).toBeInTheDocument();
    const link = await dialog.findByRole("link", { name: /Install the app on GitHub/ });
    expect(link).toHaveAttribute("href", INSTALL);
    expect(access.getByText(/^Read with an access token/)).toBeInTheDocument();
  });

  it.each<[string, { operator?: boolean; url?: string }, { app?: null }]>([
    ["someone who is not an instance admin", { operator: false }, {}],
    ["an instance without an app", {}, { app: null }],
    ["a repository on another host", { url: "https://gitlab.com/acme/docs" }, {}],
    ["a key for another host", { url: "git@gitlab.com:acme/docs.git" }, {}],
  ])("is not offered to %s", async (_, page, server) => {
    const calls = serve(server);
    renderPage(page);
    const access = await section();
    await access.findByText(/^Read with an access token/);
    if (page.operator !== false) {
      await waitFor(() => expect(calls.some((c) => c.url.endsWith("/v1/github-apps"))).toBe(true));
    }
    expect(access.queryByRole("button", { name: SWITCH })).toBeNull();
  });
});

describe("a library whose GitHub App lost access", () => {
  it("says so and links to the installation page, without asking for a token", async () => {
    serve({ kind: "github_app", jobs: [LOST] });
    renderPage({ operator: false });
    const access = await section();
    expect(await access.findByText(/has lost access to this repository/)).toBeInTheDocument();
    expect(await access.findByRole("link", { name: /Install the app on GitHub/ })).toHaveAttribute(
      "href",
      INSTALL,
    );
    expect(access.getByRole("link", { name: "Go to Re-sync" })).toHaveAttribute(
      "href",
      "#sync-heading",
    );
    expect(document.querySelector("input[type=password]")).toBeNull();
  });

  it("says it although the last sync went well, once no app reads the library", async () => {
    serve({ kind: "github_app", page: () => refusal("github_app_no_access") });
    renderPage({ operator: false });
    const access = await section();
    expect(await access.findByText(/New commits can't be read/)).toBeInTheDocument();
    expect(
      await access.findByText(/None of this server's GitHub Apps belongs/),
    ).toBeInTheDocument();
    expect(access.queryByRole("link", { name: "Go to Re-sync" })).toBeNull();
  });

  it("says it although the last sync went well, once the app is uninstalled, and links to it", async () => {
    let installed = false;
    serve({
      kind: "github_app",
      page: () => ({ status: 200, body: { url: INSTALL, installed } }),
    });
    renderPage({ operator: false });
    const access = await section();
    expect(await access.findByText(/has lost access to this repository/)).toBeInTheDocument();
    expect(await access.findByRole("link", { name: /Install the app on GitHub/ })).toHaveAttribute(
      "href",
      INSTALL,
    );
    // Nothing to sync until it is installed again.
    expect(access.queryByRole("link", { name: "Go to Re-sync" })).toBeNull();
    const sync = within(screen.getByRole("region", { name: "Re-sync" }));
    expect(sync.getByText(/^New commits wait until/)).toBeInTheDocument();
    expect(sync.queryByRole("button", { name: "Re-sync now" })).toBeNull();

    installed = true;
    act(() => void window.dispatchEvent(new Event("visibilitychange")));
    expect(await sync.findByRole("button", { name: "Re-sync now" })).toBeInTheDocument();
    expect(access.queryByText(/has lost access/)).toBeNull();
  });

  it("says when the app was suspended, and links to where that is undone", async () => {
    const page = "https://github.com/organizations/acme/settings/installations/7";
    serve({
      kind: "github_app",
      page: () => ({ status: 200, body: { url: page, installed: false, suspended: true } }),
    });
    renderPage({ operator: false });
    const access = await section();
    expect(await access.findByText(/is suspended for this repository/)).toBeInTheDocument();
    expect(
      await access.findByRole("link", { name: /Unsuspend the app on GitHub/ }),
    ).toHaveAttribute("href", page);
    expect(access.queryByText(/Install the app/)).toBeNull();
  });

  it("gives an instance admin the way back instead, which ends in a re-sync", async () => {
    let refused = true;
    const synced = { library_id: "/acme/docs", versions: [] };
    const calls = serve({
      kind: "github_app",
      jobs: [LOST],
      sync: () => (refused ? refusal("github_app_not_configured") : { status: 202, body: synced }),
    });
    renderPage();
    const access = await section();
    expect(await access.findByText("Lost: true")).toBeInTheDocument();
    expect(access.queryByText(/has lost access/)).toBeNull();

    const sync = within(screen.getByRole("region", { name: "Re-sync" }));
    await userEvent.click(sync.getByRole("button", { name: "Re-sync now" }));
    expect(await sync.findByText(/^New commits wait until/)).toBeInTheDocument();
    expect(sync.getByRole("alert")).toBeEmptyDOMElement();
    expect(sync.getByRole("link", { name: "Go to Repository access" })).toHaveAttribute(
      "href",
      "#access-heading",
    );

    expect(access.getByText("Refusals: 1")).toBeInTheDocument();
    refused = false;
    await userEvent.click(access.getByRole("button", { name: "Sync it" }));
    await waitFor(() => expect(sync.queryByRole("link")).toBeNull());
    expect(access.getByText("Lost: false")).toBeInTheDocument();
    expect(access.getByText("Synced: 1")).toBeInTheDocument();
    expect(access.getByText("Refusals: 0")).toBeInTheDocument();
    expect(sync.getByRole("button", { name: "Re-sync now" })).toHaveFocus();
    expect(calls.filter((c) => c.url.endsWith("/sync"))).toHaveLength(2);
  });

  it("leaves connecting one to an instance admin", async () => {
    serve({ kind: "github_app", page: () => refusal("github_app_gone") });
    renderPage({ operator: false });
    const access = await section();
    expect(await access.findByText(/it was deleted there/)).toBeInTheDocument();
    expect(access.queryByText(/^Lost:/)).toBeNull();
  });

  it("is over once a newer sync read it, for each version", () => {
    const jobs = (...list: object[]) => list as unknown as JobList["jobs"];
    const fine = job({ state: "succeeded" });
    expect(appLostAccess(jobs(LOST, fine))).toBe(true);
    expect(appLostAccess(jobs(fine, LOST))).toBe(false);
    expect(appLostAccess(jobs(fine, { ...LOST, version: "next" }))).toBe(true);
    // A re-processing reads nothing from GitHub.
    expect(appLostAccess(jobs(job({ kind: "retag" }), LOST))).toBe(true);
    expect(appLostAccess(jobs(job({ error_code: "github_app_suspended" })))).toBe(true);
    expect(appLostAccess([])).toBe(false);
  });

  it("is one error, in one place, after a refused re-sync", async () => {
    serve({ kind: "github_app", sync: () => refusal("github_app_no_access") });
    renderPage({ operator: false });
    const access = await section();
    const sync = within(await screen.findByRole("region", { name: "Re-sync" }));
    await userEvent.click(sync.getByRole("button", { name: "Re-sync now" }));
    expect(await access.findByText(/has lost access to this repository/)).toBeInTheDocument();
    expect(await access.findByRole("link", { name: /Install the app/ })).toBeInTheDocument();
    expect(sync.getByRole("link", { name: "Go to Repository access" })).toBeInTheDocument();
    expect(sync.getByRole("alert")).toBeEmptyDOMElement();
  });

  it("offers no re-sync while no app reads the library", async () => {
    serve({ kind: "github_app", page: () => refusal("github_app_no_access") });
    renderPage();
    const sync = within(await screen.findByRole("region", { name: "Re-sync" }));
    expect(await sync.findByRole("link", { name: "Go to Repository access" })).toBeInTheDocument();
    expect(sync.queryByRole("button", { name: "Re-sync now" })).toBeNull();
  });

  it("keeps in the re-sync what only it can say", async () => {
    let code = "github_unavailable";
    serve({ kind: "github_app", sync: () => refusal(code) });
    renderPage({ operator: false });
    const sync = within(await screen.findByRole("region", { name: "Re-sync" }));
    await userEvent.click(sync.getByRole("button", { name: "Re-sync now" }));
    expect(await sync.findByText(/GitHub can't be reached/)).toBeInTheDocument();
    // Not theirs to put right: whom to ask is said right here.
    code = "github_app_refused";
    await userEvent.click(sync.getByRole("button", { name: "Re-sync now" }));
    expect(await sync.findByText(/Ask whoever runs this server/)).toBeInTheDocument();
    expect(sync.queryByRole("link", { name: "Go to Repository access" })).toBeNull();
  });

  it("is explained wherever the repository is read", () => {
    const e = (code: string) => new HttpError(422, "/v1/x", { error: code, detail: "d" });
    const lost = { install: true, message: expect.stringMatching(/has no access/) };
    expect(explainSync(e("github_app_no_access"))).toMatchObject(lost);
    expect(explainReimport(e("github_app_no_access"))).toMatchObject(lost);
    expect(explainAddVersion(e("github_app_no_access"), "v1")).toMatchObject(lost);
    const paused = { install: true, message: expect.stringMatching(/suspended.*Unsuspend/) };
    expect(explainSync(e("github_app_suspended"))).toMatchObject(paused);
    expect(explainAddVersion(e("github_unavailable"), "v1").install).toBe(false);
    // A token or key helps as well, so the form asks for one; an outage passes.
    for (const code of ["no_access", "suspended", "gone", "refused", "not_configured"]) {
      expect(explainAddVersion(e(`github_app_${code}`), "v1").field).toBe("credential");
    }
    expect(explainAddVersion(e("github_unavailable"), "v1").field).toBeUndefined();
  });
});

describe("adding a version of a library read with the GitHub App", () => {
  const open = async () =>
    userEvent.click(await screen.findByRole("button", { name: "Add a version" }));

  it("lists the refs with the app for an instance admin, and asks for no token", async () => {
    const calls = serve({ kind: "github_app" });
    renderPage();
    await open();
    await userEvent.selectOptions(await screen.findByLabelText("Version to import"), "tag:v2.0.0");
    expect(document.querySelector("input[type=password]")).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "Add version" }));
    expect(await screen.findByText("Importing v2.0.0")).toBeInTheDocument();
    const sent = calls.filter((c) => c.method === "POST").map((c) => c.body);
    // The library tells which repository is meant: another one may have the address by now.
    expect(sent).toEqual([
      { url: HTTPS, credential: APP, library: "/acme/docs" },
      { ref: "v2.0.0" },
    ]);
  });

  it("lets anyone else type the version", async () => {
    const calls = serve({ kind: "github_app" });
    renderPage({ operator: false });
    await open();
    expect(await screen.findByText(/Only an instance admin sees its branches/)).toBeInTheDocument();
    expect(document.querySelector("input[type=password]")).toBeNull();
    await userEvent.type(screen.getByRole("textbox", { name: /Branch, tag or commit/ }), "v2.0.0");
    await userEvent.click(screen.getByRole("button", { name: "Add version" }));
    expect(await screen.findByText("Importing v2.0.0")).toBeInTheDocument();
    expect(calls.some((c) => c.url.includes("/repositories/refs"))).toBe(false);
  });

  it("stays with the app that was refused, and takes a token instead when asked to", async () => {
    const calls = serve({
      kind: "github_app",
      version: (body) => (body.credential ? undefined : refusal("github_app_no_access")),
    });
    renderPage();
    await open();
    await userEvent.selectOptions(await screen.findByLabelText("Version to import"), "tag:v2.0.0");
    await userEvent.click(screen.getByRole("button", { name: "Add version" }));

    const version = await screen.findByLabelText("Version to import");
    await waitFor(() =>
      expect(version).toHaveAccessibleDescription(/has no access to this repository/),
    );
    expect(version).toHaveFocus();
    expect(screen.queryByLabelText("Access token")).toBeNull();
    expect(await screen.findByRole("link", { name: /Install the app/ })).toHaveAttribute(
      "href",
      INSTALL,
    );
    await userEvent.click(screen.getByRole("button", { name: "Use an access token instead" }));
    const box = screen.getByLabelText("Access token");
    expect(box).toHaveFocus();
    expect(screen.queryByText(/has no access to this repository/)).toBeNull();
    const token = ["typed", "access", "value"].join("-");
    await userEvent.type(box, token);
    await userEvent.click(screen.getByRole("button", { name: "Add version" }));
    expect(await screen.findByText("Importing v2.0.0")).toBeInTheDocument();
    const sent = calls.filter((c) => c.url.endsWith("/versions")).map((c) => c.body);
    expect(sent).toEqual([
      { ref: "v2.0.0" },
      { ref: "v2.0.0", credential: { kind: "token", token } },
    ]);
  });

  it("links to the installation page when the app can't list them", async () => {
    const refused = () => refusal("github_app_no_access");
    serve({ kind: "github_app", refs: refused, version: refused });
    renderPage();
    await open();
    expect(await screen.findByText(/has no access to this repository/)).toBeInTheDocument();
    expect(await screen.findByRole("link", { name: /Install the app/ })).toBeInTheDocument();

    // Refused again at the import: said once, and the library stays with the app.
    await userEvent.type(screen.getByRole("textbox", { name: /Branch, tag or commit/ }), "v2.0.0");
    await userEvent.click(screen.getByRole("button", { name: "Add version" }));
    const typed = screen.getByRole("textbox", { name: /Branch, tag or commit/ });
    await waitFor(() =>
      expect(typed).toHaveAccessibleDescription(/has no access to this repository/),
    );
    expect(screen.queryByLabelText("Access token")).toBeNull();
    expect(screen.getAllByRole("button", { name: /access token instead/ })).toHaveLength(1);
    expect(screen.getAllByText(/has no access to this repository/)).toHaveLength(1);
    expect(screen.getAllByRole("link", { name: /Install the app/ })).toHaveLength(1);
    expect(screen.getByText(/can't be listed now: type a version/)).toBeInTheDocument();
  });
});

describe("the repository access section in Polish", () => {
  it("names the access, the switch and its warning", async () => {
    setPreferences({ language: "pl" });
    serve();
    renderPage();
    const access = within(await screen.findByRole("region", { name: "Dostęp do repozytorium" }));
    expect(await access.findByText(/^Odczytywane za pomocą tokenu dostępu/)).toBeInTheDocument();
    await userEvent.click(
      await access.findByRole("button", { name: "Użyj aplikacji GitHub App…" }),
    );
    expect(await screen.findByRole("alertdialog")).toHaveAccessibleDescription(
      /Token dostępu .* zostanie usunięty/,
    );
  });

  it("says that the app lost access", async () => {
    setPreferences({ language: "pl" });
    serve({ kind: "github_app", jobs: [LOST] });
    renderPage({ operator: false });
    expect(await screen.findByText(/straciła dostęp do tego repozytorium/)).toBeInTheDocument();
    expect(await screen.findByRole("link", { name: /Zainstaluj aplikację/ })).toBeInTheDocument();
  });
});
