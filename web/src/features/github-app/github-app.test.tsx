import { QueryClient, QueryClientProvider, useQuery } from "@tanstack/react-query";
import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { type ReactNode, StrictMode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { GITHUB_APP_KEY } from "@/shared/config/query-keys";
import { resetPreferences, setPreferences } from "@/shared/lib/preferences";
import { TestRouter } from "@/shared/lib/test-router";
import { ConnectApp, GitHubAppPage, parseSetupReturn, useSetupReturn } from "./index";
import { validateSetup } from "./model/app";

const PEM = `-----BEGIN RSA PRIVATE KEY-----\n${"QUJD".repeat(16)}\n-----END RSA PRIVATE KEY-----`;
const APP = {
  base_url: "https://github.com",
  origin: "web_ui",
  client_id: "Iv23li",
  name: "Docs reader",
  page: "https://github.com/apps/docs-reader",
  owner: "acme",
  organization: true,
  unreadable: false,
  libraries: 0,
};
const OTHER = {
  ...APP,
  client_id: "Iv99zz",
  name: "Umbrella reader",
  page: "https://github.com/apps/umbrella-reader",
  owner: "umbrella",
};
const REACH = {
  install_page: `${APP.page}/installations/new`,
  installations: [
    {
      account: "acme",
      page: "https://github.com/organizations/acme/settings/installations/7",
      every_repository: false,
      suspended: false,
      total: 2,
      repositories: [
        { name: "acme/api", url: "https://github.com/acme/api", private: false, library: null },
        {
          name: "acme/docs",
          url: "https://github.com/acme/docs",
          private: true,
          library: "/acme/docs",
        },
      ],
    },
  ],
};
const NOWHERE = { ...REACH, installations: [] };
const on = (more: object) => ({
  status: 200,
  body: { ...REACH, installations: [{ ...REACH.installations[0], ...more }] },
});
const RETURNED = { code: "one-time", state: "guess-me-not" };

type Reply = { status: number; body?: unknown };
interface Call {
  method: string;
  path: string;
  body: unknown;
}
const refusal = (error: string, status = 422): Reply => ({
  status,
  body: { error, detail: "server words", fields: [] },
});

/** A server that has `apps`; a change succeeds and is what the next question finds. */
function serve(apps: { client_id: string }[] = [], routes: Record<string, Reply> = {}) {
  let current = apps;
  const calls: Call[] = [];
  const change = (method: string, path: string): Reply => {
    if (method === "DELETE") {
      current = current.filter((app) => !path.endsWith(`/${app.client_id}`));
      return { status: 204 };
    }
    if (path.endsWith("/setups")) {
      const action = "https://github.com/settings/apps/new?state=s";
      return { status: 201, body: { action, manifest: { name: "ExactDocs 1a2b" } } };
    }
    current = [...current.filter((app) => app.client_id !== APP.client_id), APP];
    return { status: 200, body: { apps: current } };
  };
  const answer = (method: string, path: string): Reply => {
    const set = routes[`${method} ${path}`];
    if (set) return set;
    if (path.endsWith("/repositories")) return { status: 200, body: NOWHERE };
    return method === "GET" ? { status: 200, body: { apps: current } } : change(method, path);
  };
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init?: RequestInit) => {
      const method = init?.method ?? "GET";
      const path = url.replace("/api/v1", "");
      calls.push({ method, path, body: init?.body ? JSON.parse(String(init.body)) : undefined });
      const reply = answer(method, path);
      return reply.status === 204
        ? new Response(null, { status: 204 })
        : Response.json(reply.body, { status: reply.status });
    }),
  );
  return calls;
}

function renderPage(returned = {}) {
  const taken = vi.fn();
  const adding = vi.fn();
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <StrictMode>
      <QueryClientProvider client={queryClient}>
        <TestRouter
          pages={{
            "/": () => (
              <GitHubAppPage returned={returned} onReturnTaken={taken} onAddRepository={adding} />
            ),
            "/libraries/new": () => <p>The add form</p>,
            "/libraries/$owner/$repo": () => <p>The library</p>,
          }}
        />
      </QueryClientProvider>
    </StrictMode>,
  );
  return { taken, adding, queryClient };
}

const changes = (calls: Call[]) => calls.filter((c) => c.method !== "GET");
const button = (name: string | RegExp) => screen.findByRole("button", { name });
const title = () => screen.getByRole("heading", { level: 1 });

/** Fill in the form of an existing app. */
async function fillIn({ client = "Iv23li", key = PEM } = {}) {
  if (client) await userEvent.type(await screen.findByLabelText("Client ID"), client);
  if (key) {
    await userEvent.upload(
      document.querySelector<HTMLInputElement>("#app-key-file") as HTMLInputElement,
      new File([key], "app.pem"),
    );
    await screen.findByText("Key read from app.pem.");
  }
}

let posted: { action: string; fields: Record<string, string> }[];
beforeEach(() => {
  posted = [];
  vi.spyOn(HTMLFormElement.prototype, "submit").mockImplementation(function (
    this: HTMLFormElement,
  ) {
    const fields = Object.fromEntries([...new FormData(this)].map(([k, v]) => [k, String(v)]));
    posted.push({ action: this.action, fields });
  });
});
afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  resetPreferences();
  localStorage.clear();
});

it("says when the connected app was deleted on GitHub, until another one is connected", async () => {
  const gone: Record<string, Reply> = {
    "GET /github-apps/Iv23li/repositories": {
      status: 422,
      body: { error: "github_app_gone", detail: "server words", fields: [] },
    },
  };
  serve([APP], gone);
  renderPage();
  expect(await screen.findByText(/GitHub no longer has this app/)).toBeVisible();

  await userEvent.click(await button("Connect another app"));
  await fillIn();
  delete gone["GET /github-apps/Iv23li/repositories"];
  await userEvent.click(await button("Connect app"));
  expect(await screen.findByRole("link", { name: /Install on GitHub/ })).toBeVisible();
  expect(screen.queryByText(/GitHub no longer has this app/)).toBeNull();
});

describe("creating the app on GitHub", () => {
  it("posts what the app may do to GitHub, for a person or an organization", async () => {
    const calls = serve();
    renderPage();
    await userEvent.type(
      await screen.findByLabelText("Account or organization (optional)"),
      "acme-inc",
    );
    // The name GitHub is about to suggest looks odd without a word about it.
    expect(await button("Continue on GitHub")).toHaveAccessibleDescription(
      /suggests “ExactDocs acme-inc”/,
    );
    await userEvent.click(await button("Continue on GitHub"));

    await waitFor(() => expect(posted).toHaveLength(1));
    expect(changes(calls)).toEqual([
      {
        method: "POST",
        path: "/github-apps/setups",
        body: {
          return_url: `${window.location.origin}/github-app`,
          base_url: "https://github.com/",
          account: "acme-inc",
        },
      },
    ]);
    expect(posted[0]).toEqual({
      action: "https://github.com/settings/apps/new?state=s",
      fields: { manifest: '{"name":"ExactDocs 1a2b"}' },
    });
    expect(document.querySelector("input[name=manifest]")).toBeNull();
  });

  it.each([
    ["a", true],
    ["acme-inc", true],
    ["a".repeat(39), true],
    ["a".repeat(40), false],
    ["acme-", false],
    ["-acme", false],
  ])("takes the account %s as the server does (%s)", (account, taken) => {
    const { account: refused } = validateSetup({ account, address: "https://github.com/" }, "en");
    expect(refused === undefined).toBe(taken);
  });

  it("goes to GitHub without waiting for anything else to load", async () => {
    serve();
    const answer = fetch;
    let started = false;
    vi.stubGlobal(
      "fetch",
      vi.fn((url: string, init?: RequestInit) => {
        if (started) return new Promise<Response>(() => {});
        started = init?.method === "POST";
        return answer(url, init);
      }),
    );
    renderPage();
    await userEvent.click(await button("Continue on GitHub"));
    await waitFor(() => expect(posted).toHaveLength(1));
  });

  it("leaves nobody for GitHub who left the form while the server was asked", async () => {
    serve();
    const answer = fetch;
    let respond = () => {};
    const held = new Promise<void>((resolve) => {
      respond = resolve;
    });
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string, init?: RequestInit) => {
        if (init?.method === "POST") await held;
        return answer(url, init);
      }),
    );
    const queryClient = new QueryClient();
    const { unmount } = render(
      <QueryClientProvider client={queryClient}>
        <TestRouter
          pages={{
            "/": () => (
              <GitHubAppPage returned={{}} onReturnTaken={vi.fn()} onAddRepository={vi.fn()} />
            ),
          }}
        />
      </QueryClientProvider>,
    );
    await userEvent.click(await button("Continue on GitHub"));
    await waitFor(() => expect(queryClient.isMutating()).toBe(1));
    unmount();
    respond();
    await waitFor(() => expect(queryClient.isMutating()).toBe(0));
    expect(posted).toEqual([]);
  });

  it("asks for a real organization name before anything is sent", async () => {
    const calls = serve();
    renderPage();
    const organization = await screen.findByLabelText("Account or organization (optional)");
    await userEvent.type(organization, "acme/inc");
    await userEvent.click(await button("Continue on GitHub"));

    expect(organization).toHaveFocus();
    expect(organization).toHaveAccessibleDescription(/name as in its address on GitHub/);
    expect(changes(calls)).toEqual([]);
  });

  it("hands GitHub's answer over once, takes it out of the address and shows the app", async () => {
    const calls = serve();
    const { taken } = renderPage(RETURNED);

    expect(await screen.findByRole("link", { name: /Docs reader/ })).toHaveAttribute(
      "href",
      APP.page,
    );
    expect(changes(calls)).toEqual([
      { method: "POST", path: "/github-apps/setups/finish", body: RETURNED },
    ]);
    expect(taken).toHaveBeenCalledTimes(1);
    expect(title()).toHaveFocus();
    expect(await screen.findByRole("link", { name: /Install on GitHub/ })).toHaveAttribute(
      "href",
      `${APP.page}/installations/new`,
    );
  });

  it.each(["github_app_setup_failed", "validation_error"])(
    "says to start again after an answer nobody asked for (%s)",
    async (error) => {
      serve([], { "POST /github-apps/setups/finish": refusal(error) });
      renderPage(RETURNED);

      expect(await screen.findByText(/Nothing was connected.*Start again/)).toBeVisible();
      expect(await button("Continue on GitHub")).toBeVisible();
    },
  );

  it("reads only the code and the state from the address", () => {
    expect(parseSetupReturn({ code: "a", state: 12, installation_id: "7" })).toEqual({
      code: "a",
      state: "12",
    });
    expect(parseSetupReturn({ code: ["a"], state: "" })).toEqual({});
  });
});

describe("connecting an app that exists", () => {
  it("sends its details, forgets the key and shows the app", async () => {
    const calls = serve();
    const { queryClient } = renderPage();
    await fillIn();
    await userEvent.click(await button("Connect app"));

    expect(await screen.findByRole("heading", { name: "Organizations" })).toBeVisible();
    expect(changes(calls)).toEqual([
      {
        method: "PUT",
        path: "/github-apps",
        body: { client_id: "Iv23li", private_key: PEM, base_url: "https://github.com/" },
      },
    ]);
    expect(document.body.innerHTML).not.toContain("QUJD");
    expect(
      JSON.stringify(
        queryClient
          .getQueryCache()
          .getAll()
          .map((q) => q.state),
      ),
    ).not.toContain("QUJD");
  });

  it("checks the boxes first and goes to the first wrong one", async () => {
    const calls = serve();
    renderPage();
    await userEvent.click(await button("Connect app"));
    expect(screen.getByLabelText("Client ID")).toHaveFocus();
    expect(screen.getByLabelText("Client ID")).toHaveAccessibleDescription(/Enter the app's/);

    await fillIn({ key: "ssh-rsa AAAA" });
    await userEvent.click(await button("Connect app"));
    expect(screen.getByLabelText("Private key")).toHaveFocus();
    expect(screen.getByLabelText("Private key")).toHaveAccessibleDescription(/isn't a private key/);
    expect(changes(calls)).toEqual([]);
  });

  it.each([
    ["github_app_refused", /does not accept this key for this client ID/],
    ["invalid_github_app", /No GitHub App answers to these details/],
    ["github_unavailable", /GitHub can't be reached/],
  ])("keeps what was typed when it is refused (%s)", async (error, words) => {
    serve([], { "PUT /github-apps": refusal(error) });
    renderPage();
    await fillIn();
    await userEvent.click(await button("Connect app"));

    expect(await screen.findByText(words)).toBeVisible();
    expect(screen.getByLabelText("Client ID")).toHaveValue("Iv23li");
  });
});

describe("the connected apps", () => {
  it("says how many libraries stop before one is removed, and keeps the others", async () => {
    const calls = serve([{ ...APP, libraries: 3 }, OTHER]);
    renderPage();
    await userEvent.click(await button("Remove Docs reader"));
    const dialog = await screen.findByRole("alertdialog", { name: "Remove Docs reader?" });
    expect(dialog).toHaveTextContent(/3 libraries are read with it\. They stop syncing until/);
    expect(dialog).toHaveTextContent(/imported versions stay available/);
    expect(changes(calls)).toEqual([]);

    await userEvent.click(within(dialog).getByRole("button", { name: "Remove app" }));
    await screen.findByRole("alertdialog", { name: "Delete Docs reader on GitHub too?" });
    await userEvent.click(await button("Close"));
    await waitFor(() => expect(screen.queryByRole("link", { name: /Docs reader/ })).toBeNull());
    expect(screen.getByRole("link", { name: /Umbrella reader/ })).toBeVisible();
    expect(changes(calls)).toEqual([
      { method: "DELETE", path: "/github-apps/Iv23li", body: undefined },
    ]);
    await waitFor(() => expect(title()).toHaveFocus());

    await userEvent.click(await button("Remove Umbrella reader"));
    await userEvent.click(await button("Remove app"));
    await userEvent.click(await button("Close"));
    expect(await button("Continue on GitHub")).toBeVisible(); // none left: connect one
  });

  it.each([
    [true, "https://github.com/organizations/acme/settings/apps/docs-reader/advanced", /owner of/],
    [false, "https://github.com/settings/apps/docs-reader/advanced", /signed in there as acme/],
  ])(
    "goes on to deleting a removed app on GitHub, in the same dialog",
    async (organization, page, who) => {
      serve([{ ...APP, organization }, OTHER]);
      renderPage();
      await userEvent.click(await button("Remove Docs reader"));
      expect(await screen.findByRole("alertdialog")).toHaveTextContent(
        /next you can delete it there too/,
      );
      await userEvent.click(await button("Remove app"));
      const link = await screen.findByRole("link", { name: /Delete on GitHub/ });
      expect(link).toHaveAttribute("href", page);
      expect(link).toHaveAttribute("target", "_blank");
      expect(screen.getByRole("alertdialog")).toHaveTextContent(who);
      expect(screen.queryByRole("button", { name: "Remove app" })).toBeNull();
      await waitFor(() => expect(screen.queryByText("Docs reader")).toBeNull()); // off the list

      await userEvent.click(link);
      await waitFor(() => expect(screen.queryByRole("alertdialog")).toBeNull());
      expect(title()).toHaveFocus();
    },
  );

  it("offers no deletion on GitHub of an app that is gone there", async () => {
    serve([APP], { "GET /github-apps/Iv23li/repositories": refusal("github_app_gone") });
    renderPage();
    expect(await screen.findByText(/GitHub no longer has this app/)).toBeVisible();
    await userEvent.click(await button("Remove Docs reader"));
    expect(await screen.findByRole("alertdialog")).not.toHaveTextContent(/stays on GitHub/);
    await userEvent.click(await button("Remove app"));
    await waitFor(() => expect(title()).toHaveFocus());
    expect(screen.queryByRole("link", { name: /Delete on GitHub/ })).toBeNull();
  });

  it("names the account of each, and takes another beside them", async () => {
    serve([OTHER]);
    renderPage();
    expect(await screen.findByRole("heading", { name: "umbrella" })).toBeVisible();
    expect(screen.queryByLabelText("Client ID")).toBeNull();
    await userEvent.click(await button("Connect another app"));
    await fillIn();
    await userEvent.click(await button("Connect app"));

    expect(await screen.findByRole("link", { name: /Docs reader/ })).toBeVisible();
    expect(screen.getByRole("link", { name: /Umbrella reader/ })).toBeVisible();
    expect(screen.queryByLabelText("Client ID")).toBeNull();
  });

  it("has no way to change the one of the server's configuration", async () => {
    const unknown = { name: null, page: null, owner: null, organization: null };
    serve([{ ...APP, ...unknown, origin: "configuration" }] as never);
    renderPage();

    expect(await screen.findByRole("heading", { name: "Connected apps" })).toBeVisible();
    expect(await screen.findByText(/set in the server's configuration/)).toBeVisible();
    expect(screen.getByText("Iv23li")).toBeVisible();
    expect(screen.queryByRole("button", { name: /Remove/ })).toBeNull();
    expect(await button("Connect another app")).toBeVisible();
  });

  it("can be connected again when the server can't read it", async () => {
    serve([{ ...APP, base_url: null, name: null, page: null, unreadable: true }] as never);
    renderPage();

    expect(await screen.findByText(/secret key has changed since the app/)).toBeVisible();
    await userEvent.click(await button("Connect another app"));
    await fillIn();
    await userEvent.click(await button("Connect app"));
    expect(await screen.findByRole("link", { name: /Docs reader/ })).toBeVisible();
    expect(screen.queryByText(/secret key has changed/)).toBeNull();
  });

  it("speaks Polish, plural forms included", async () => {
    setPreferences({ language: "pl" });
    serve([{ ...APP, libraries: 5 }] as never, {
      "GET /github-apps/Iv23li/repositories": on({ total: 5 }),
    });
    renderPage();
    expect(await screen.findByText("5 bibliotek")).toBeVisible();
    expect(screen.getByRole("heading", { name: "Organizacje" })).toBeVisible();
    expect(await screen.findByRole("heading", { name: "Czyta 5 repozytoriów" })).toBeVisible();
    await userEvent.click(await button("Usuń Docs reader"));
    expect(await screen.findByRole("alertdialog")).toHaveTextContent(/Czyta ona 5 bibliotek\./);
  });
});

describe("the repositories of an app", () => {
  const PATH = "GET /github-apps/Iv23li/repositories";
  const list = () => screen.findByRole("list", { name: /^Reads/ });

  it("puts people and organizations apart, each app under its account", async () => {
    const own = { ...APP, client_id: "Iv11", name: "My reader", owner: "ann", organization: false };
    serve([OTHER, APP, own]);
    renderPage();
    const personal = await screen.findByRole("region", { name: "Personal account" });
    const names = (region: HTMLElement) =>
      within(region)
        .getAllByRole("heading", { level: 3 })
        .map((heading) => heading.textContent);
    expect(names(personal)).toEqual(["ann"]);
    expect(names(screen.getByRole("region", { name: "Organizations" }))).toEqual([
      "acme",
      "umbrella",
    ]);
    expect(screen.queryByRole("region", { name: "Other apps" })).toBeNull();
  });

  it("opens the library of one, and starts the add form with another", async () => {
    serve([APP], { [PATH]: { status: 200, body: REACH } });
    const { adding } = renderPage();
    const rows = within(await list()).getAllByRole("listitem");
    expect(rows.map((row) => row.textContent)).toEqual([
      "acme/apiAdd as a library acme/api",
      "acme/docsOpen library acme/docs",
    ]);
    expect(screen.getByRole("link", { name: "Open library acme/docs" })).toHaveAttribute(
      "href",
      "/libraries/acme/docs",
    );
    await userEvent.click(screen.getByRole("link", { name: "Add as a library acme/api" }));
    expect(adding).toHaveBeenCalledWith("https://github.com/acme/api", false);
    expect(await screen.findByText("The add form")).toBeVisible();
  });

  it("changes them on GitHub, and shows the change after coming back", async () => {
    const routes: Record<string, Reply> = { [PATH]: { status: 200, body: REACH } };
    serve([APP], routes);
    renderPage();
    const change = await screen.findByRole("link", { name: /Add or remove on GitHub/ });
    expect(change).toHaveAttribute("href", REACH.installations[0]?.page);
    expect(change).toHaveAttribute("target", "_blank");
    expect(within(await list()).getAllByRole("listitem")).toHaveLength(2);

    routes[PATH] = on({ total: 1, repositories: REACH.installations[0]?.repositories.slice(1) });
    act(() => void window.dispatchEvent(new Event("visibilitychange")));
    expect(await screen.findByRole("heading", { name: "Reads 1 repository" })).toBeVisible();
    expect(screen.queryByText("acme/api")).toBeNull();
  });

  it("shows a long list bit by bit, and says how many GitHub alone lists", async () => {
    const repositories = Array.from({ length: 100 }, (_, n) => ({
      name: `acme/r${n}`,
      url: `https://github.com/acme/r${n}`,
      library: null,
    }));
    serve([APP], { [PATH]: on({ every_repository: true, total: 130, repositories }) });
    renderPage();
    expect(within(await list()).getAllByRole("listitem")).toHaveLength(8);
    expect(screen.getByText(/reads every repository of acme/)).toBeVisible();
    await userEvent.click(await button("Show all 100"));
    expect(within(await list()).getAllByRole("listitem")).toHaveLength(100);
    expect(screen.getByText("30 more are on GitHub only.")).toBeVisible();
  });

  it("says when an app reads nothing, and why", async () => {
    const twin = { ...APP, client_id: "Iv77", name: "Spare reader" };
    serve([APP, twin, OTHER], {
      [PATH]: { status: 200, body: REACH },
      "GET /github-apps/Iv99zz/repositories": on({ suspended: true, total: 0, repositories: [] }),
    });
    renderPage();
    expect(await screen.findByText(/acme has another app here.*remove this one/)).toBeVisible();
    expect(screen.getByRole("link", { name: /Install on GitHub/ })).toHaveAttribute(
      "href",
      NOWHERE.install_page,
    );
    expect(await screen.findByRole("heading", { name: "Suspended on GitHub" })).toBeVisible();
  });

  it.each([
    ["github_app_refused", /GitHub refuses the app's key/],
    ["github_unavailable", /GitHub can't be reached/],
  ])("keeps the app removable when GitHub does not list them (%s)", async (error, words) => {
    serve([APP], { [PATH]: refusal(error) });
    renderPage();
    expect(await screen.findByText(words)).toBeVisible();
    expect(await button("Remove Docs reader")).toBeEnabled();
  });
});

/** The boxes in the form of a library, as the route puts them there. */
function Inside({
  returned,
  events,
  account,
}: {
  returned: object;
  events: Record<string, () => void>;
  account?: { name: string; organization: boolean | null } | undefined;
}) {
  const finish = useSetupReturn(returned, events.onTaken as () => void);
  return (
    <form onSubmit={events.onOuterSubmit}>
      <ConnectApp
        returnPath="/libraries/new"
        finish={finish}
        account={account}
        onLeave={events.onLeave as () => void}
        onConnected={events.onConnected as () => void}
      />
    </form>
  );
}

/** The form's question which app a repository has. */
function Place({ ask }: { ask: () => Promise<string> }) {
  const { data } = useQuery({ queryKey: [...GITHUB_APP_KEY, "installation"], queryFn: ask });
  return <p>Read with {data ?? "nobody knows"}</p>;
}

describe("connecting an app inside another form", () => {
  function renderInside(
    returned = {},
    account?: Parameters<typeof Inside>[0]["account"],
    beside?: ReactNode,
  ) {
    const events = {
      onTaken: vi.fn(),
      onOuterSubmit: vi.fn((event?: Event) => event?.preventDefault()),
      onLeave: vi.fn(),
      onConnected: vi.fn(),
    };
    const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={queryClient}>
        <Inside returned={returned} events={events} account={account} />
        {beside}
      </QueryClientProvider>,
    );
    return events;
  }

  it("creates it on github.com and comes back to that form, by keyboard too", async () => {
    const calls = serve();
    const events = renderInside();
    expect(screen.queryByLabelText("GitHub address")).toBeNull();
    await userEvent.type(
      screen.getByLabelText("Account or organization (optional)"),
      "acme{Enter}",
    );

    await waitFor(() => expect(posted).toHaveLength(1));
    expect(changes(calls).map((c) => c.body)).toEqual([
      {
        return_url: `${window.location.origin}/libraries/new`,
        base_url: "https://github.com/",
        account: "acme",
      },
    ]);
    expect(events.onLeave).toHaveBeenCalledTimes(1);
    expect(events.onOuterSubmit).not.toHaveBeenCalled();
  });

  it.each([
    [true, /belongs to umbrella, so the app has to/],
    [false, /Be signed in to GitHub as umbrella/],
    [null, /Leave this empty if that is your own/],
  ])("proposes the repository's owner (an organization: %s)", async (organization, words) => {
    const calls = serve();
    renderInside({}, { name: "umbrella", organization });
    const field = screen.getByLabelText("Account or organization (optional)");
    expect(field).toHaveValue("umbrella");
    expect(field).toHaveAccessibleDescription(words);

    await userEvent.click(await button("Continue on GitHub"));
    await waitFor(() => expect(posted).toHaveLength(1));
    const sent = changes(calls)[0]?.body as { account: string; organization?: boolean };
    expect([sent.account, sent.organization ?? null]).toEqual(["umbrella", organization]);
  });

  it("takes an app that exists instead", async () => {
    const calls = serve();
    const events = renderInside();
    await userEvent.click(await button("I already have an app"));
    await fillIn();
    await userEvent.click(await button("Connect app"));

    await waitFor(() => expect(events.onConnected).toHaveBeenCalledTimes(1));
    expect(changes(calls)[0]?.body).toEqual({
      client_id: "Iv23li",
      private_key: PEM,
      base_url: "https://github.com/",
    });
    expect(events.onOuterSubmit).not.toHaveBeenCalled();
  });

  it("drops what was asked of GitHub before the app was connected, and asks again", async () => {
    serve();
    const answers: ((app: string) => void)[] = [];
    const ask = () => new Promise<string>((answer) => answers.push(answer));
    renderInside(RETURNED, undefined, <Place ask={ask} />);
    await waitFor(() => expect(answers).toHaveLength(2));
    answers[0]?.("no app");
    answers[1]?.("Docs reader");
    expect(await screen.findByText("Read with Docs reader")).toBeVisible();
  });

  it("says there when GitHub's answer connected nothing", async () => {
    serve([], { "POST /github-apps/setups/finish": refusal("github_app_setup_failed") });
    const events = renderInside(RETURNED);
    expect(await screen.findByText(/Nothing was connected.*Start again/)).toBeVisible();
    expect(events.onTaken).toHaveBeenCalledTimes(1);
  });
});
