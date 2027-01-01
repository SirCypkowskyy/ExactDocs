import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { resetPreferences, setPreferences } from "@/shared/lib/preferences";
import { TestRouter } from "@/shared/lib/test-router";
import { PLACE_DEBOUNCE_MS } from "./constants";
import { AddLibraryPage, keepAddress } from "./index";

const SHA = "a1b2c3d4e5f60718293a4b5c6d7e8f9012345678";
const DOCS = "https://github.com/acme/docs";
const SECRET = "https://github.com/acme/secret";
const GITLAB = "https://gitlab.com/acme/docs";
const INSTALL = "https://github.com/apps/docs-reader/installations/new";
const TOKEN = ["typed", "access", "value"].join("-");
const APP = { kind: "github_app" };

/** What GitHub says of a repository and the instance's app. */
const NEEDS_ONE = {
  installed: false,
  app: null,
  page: null,
  lost: null,
  lost_because: null,
  organization: true,
};
const MISSING = { ...NEEDS_ONE, app: "Docs reader", page: INSTALL, organization: null };
const INSTALLED = { ...MISSING, installed: true };

type Reply = { status: number; body: unknown };
interface Call {
  method: string;
  url: string;
  body: Record<string, unknown> | undefined;
}
const refusal = (error: string): Reply => ({
  status: 422,
  body: { error, detail: "server words", fields: [] },
});

const some = (): Reply => ({ status: 200, body: { apps: [{ base_url: "https://github.com" }] } });
const none = (): Reply => ({ status: 200, body: { apps: [] } });

/** A server with an app on github.com, installed on no repository yet unless `routes` says other. */
function serve(
  routes: {
    app?: () => Reply | Promise<Reply>;
    place?: (url: string) => object | Reply | Promise<object>;
    check?: (body: Record<string, unknown>) => Reply | undefined;
    preview?: () => Reply | undefined;
    add?: () => Reply | undefined;
  } = {},
) {
  const calls: Call[] = [];
  const answer = async (method: string, url: string, body: Record<string, unknown>) => {
    if (url.endsWith("/v1/github-apps/installation")) {
      const said = (await routes.place?.(String(body.url))) ?? MISSING;
      return "status" in said ? (said as Reply) : { status: 200, body: said };
    }
    if (url.endsWith("/v1/github-apps")) return (await routes.app?.()) ?? some();
    if (url.endsWith("/v1/repositories/check")) {
      const id = new URL(String(body.url)).pathname;
      const found = { host: "github", library_id: id, default_branch: "main" };
      return (
        routes.check?.(body) ?? { status: 200, body: { ...found, host_key_fingerprint: null } }
      );
    }
    if (url.includes("/v1/repositories/refs")) {
      const branches = [{ name: "main", commit_sha: SHA }];
      const body = { default_branch: "main", branches, tags: [], truncated: false };
      return { status: 200, body };
    }
    if (url.endsWith("/v1/repositories/preview")) {
      const refused = routes.preview?.();
      if (refused) return refused;
      return {
        status: 200,
        body: {
          ref: "main",
          ref_kind: "branch",
          commit_sha: SHA,
          files: ["docs/a.md"],
          total: 1,
          truncated: false,
          include_paths: null,
          exclude_paths: null,
          context7: null,
          context7_warning: null,
        },
      };
    }
    if (url.endsWith("/v1/libraries") && method === "POST") {
      return (
        routes.add?.() ?? {
          status: 201,
          body: {
            library_id: body.library_id,
            ref: "main",
            ref_kind: "branch",
            commit_sha: SHA,
            job_id: "j1",
          },
        }
      );
    }
    return { status: 404, body: {} };
  };
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init?: RequestInit) => {
      const method = init?.method ?? "GET";
      const body = init?.body ? JSON.parse(String(init.body)) : undefined;
      calls.push({ method, url, body });
      const reply = await answer(method, url, body);
      return Response.json(reply.body, { status: reply.status });
    }),
  );
  return calls;
}

/** Stands in for the github-app slice's list of the repositories its apps read. */
const picker = (onPick: (url: string, isPrivate: boolean) => void) => (
  <>
    <button type="button" onClick={() => onPick(DOCS, true)}>
      Pick a private one
    </button>
    <button type="button" onClick={() => onPick(DOCS, false)}>
      Pick a public one
    </button>
  </>
);

/** Stands in for the github-app slice's boxes: leaves for GitHub, or connects an app right here. */
const connectApp = (events: {
  account: { name: string; organization: boolean | null } | undefined;
  onLeave: () => void;
  onConnected: () => void;
}) => (
  <>
    {events.account?.organization && <p>For {events.account.name}, an organization</p>}
    <button type="button" onClick={events.onLeave}>
      Leave for GitHub
    </button>
    <button type="button" onClick={events.onConnected}>
      Connected here
    </button>
  </>
);

function renderAdd(operator = true) {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={queryClient}>
      <TestRouter
        pages={{
          "/": () => <p>Libraries home</p>,
          "/libraries/new": () => (
            <AddLibraryPage operator={operator} connectApp={connectApp} picker={picker} />
          ),
        }}
        start="/libraries/new"
      />
    </QueryClientProvider>,
  );
}

const address = () => screen.findByLabelText(/^(Repository address|Adres repozytorium)$/);
const app = () => screen.queryByRole("radio", { name: "GitHub App" });
const secretBox = () => document.querySelector<HTMLInputElement>("input[type=password]");
const check = () => userEvent.click(screen.getByRole("button", { name: "Check repository" }));
/** The steps, the one to do now (0-based; -1: none), and coming back from another tab. */
const steps = () =>
  within(screen.getByRole("list", { name: "Reading it with the GitHub App" })).getAllByRole(
    "listitem",
  );
const current = () => steps().findIndex((step) => step.getAttribute("aria-current") === "step");
const comeBack = () => act(() => window.dispatchEvent(new Event("visibilitychange")));
const checks = (calls: Call[]) =>
  calls.filter((c) => c.url.endsWith("/v1/repositories/check")).map((c) => c.body);

async function enterPrivate(url: string) {
  await userEvent.type(await address(), url);
  await userEvent.click(screen.getByRole("checkbox"));
}

afterEach(() => {
  vi.unstubAllGlobals();
  resetPreferences();
  localStorage.clear();
  sessionStorage.clear();
});

describe("adding a private repository with the GitHub App", () => {
  it("selects the app and asks for no token, then checks, previews and imports with it", async () => {
    const calls = serve();
    renderAdd();
    await enterPrivate(DOCS);

    const ways = await screen.findByRole("group", { name: "How ExactDocs reads it" });
    expect(within(ways).getAllByRole("radio")).toHaveLength(2);
    expect(app()).toBeChecked();
    expect(app()).toHaveAccessibleDescription(/Nothing to paste/);
    expect(screen.getByRole("radio", { name: "Access token" })).toHaveAccessibleDescription(
      /You paste a token/,
    );
    expect(secretBox()).toBeNull();
    expect(await screen.findByRole("link", { name: /Install on GitHub/ })).toBeVisible();

    await check();
    expect(await screen.findByLabelText("Library ID")).toHaveValue("/acme/docs");
    await screen.findByLabelText("Version to import");
    await userEvent.click(screen.getByRole("button", { name: "Preview" }));
    await waitFor(() =>
      expect(calls.some((c) => c.url.endsWith("/v1/repositories/preview"))).toBe(true),
    );
    const counted = () => calls.filter((c) => c.url.endsWith("/v1/github-apps")).length;
    const before = counted();
    await userEvent.click(screen.getByRole("button", { name: "Add library" }));
    expect(await screen.findByRole("heading", { name: "Import" })).toBeInTheDocument();
    await waitFor(() => expect(counted()).toBe(before + 1)); // one more library is read with it

    const sent = calls
      .filter((c) => c.method === "POST" && c.body?.credential)
      .map((c) => [c.url, c.body?.credential]);
    expect(sent).toEqual([
      ["/api/v1/repositories/check", APP],
      ["/api/v1/repositories/refs", APP],
      ["/api/v1/repositories/preview", APP],
      ["/api/v1/libraries", APP],
    ]);
  });

  it("is over the refusal as soon as the app is installed", async () => {
    let installed = false;
    const calls = serve({
      place: () => (installed ? INSTALLED : MISSING),
      check: () => (installed ? undefined : refusal("github_app_no_access")),
    });
    renderAdd();
    await enterPrivate(SECRET);
    await waitFor(() => expect(app()).toBeChecked());
    await check();

    expect(await screen.findByText(/has no access to this repository/)).toBeInTheDocument();
    const link = await screen.findByRole("link", { name: /Install on GitHub/ });
    expect(link).toHaveAttribute("href", INSTALL);
    expect(link).toHaveAttribute("target", "_blank");
    expect(link).toHaveAttribute("rel", expect.stringContaining("noopener"));
    expect(link).toHaveAccessibleName(/opens in a new tab/);
    // The refusal is announced: focus is on the choice, which the sentence describes.
    expect(app()).toHaveFocus();
    expect(app()).toHaveAccessibleDescription(/has no access to this repository/);
    expect(await address()).toHaveValue(SECRET);

    installed = true;
    comeBack();
    await waitFor(() => expect(screen.queryByText(/has no access/)).toBeNull());
    expect(current()).toBe(2);
    await check();
    expect(await screen.findByLabelText("Library ID")).toHaveValue("/acme/secret");
    expect(checks(calls)).toEqual([
      { url: SECRET, credential: APP },
      { url: SECRET, credential: APP },
    ]);
  });

  it("believes a refusal over what GitHub said of the installation", async () => {
    serve({ place: () => INSTALLED, check: () => refusal("github_app_no_access") });
    renderAdd();
    await enterPrivate(SECRET);
    await waitFor(() => expect(current()).toBe(2));
    await check();
    expect(await screen.findByText(/has no access to this repository/)).toBeVisible();
    expect(current()).toBe(1);
    expect(screen.getByRole("link", { name: /Install on GitHub/ })).toBeVisible();
  });

  it.each(["Preview", "Add library"])(
    "goes back to the app's step when it was suspended before “%s”",
    async (button) => {
      const page = "https://github.com/settings/installations/7";
      const suspended = { ...MISSING, page, suspended: true };
      let place: object | Promise<object> = INSTALLED;
      const refuse = () => (place === INSTALLED ? undefined : refusal("github_app_suspended"));
      serve({ place: () => place, preview: refuse, add: refuse });
      renderAdd();
      await enterPrivate(SECRET);
      await waitFor(() => expect(current()).toBe(2));
      await check();
      await screen.findByLabelText("Library ID");
      expect(current()).toBe(-1); // read: every step is behind

      let say = (_: object) => {};
      place = new Promise<object>((resolve) => {
        say = resolve;
      });
      await userEvent.click(screen.getByRole("button", { name: button }));
      expect(await screen.findByText(/is suspended on GitHub/)).toBeInTheDocument();
      expect(current()).toBe(1); // also before GitHub says so of the installation
      say(suspended);
      expect(await screen.findByRole("link", { name: /Unsuspend on GitHub/ })).toHaveAttribute(
        "href",
        page,
      );

      place = INSTALLED;
      comeBack();
      await waitFor(() => expect(screen.queryByText(/is suspended on GitHub/)).toBeNull());
      expect(current()).toBe(-1);
      expect(screen.getByLabelText("Library ID")).toHaveValue("/acme/secret");
    },
  );

  it("takes an access token instead after the app was refused", async () => {
    const calls = serve({
      check: (body) =>
        (body.credential as { kind: string }).kind === "github_app"
          ? refusal("github_app_no_access")
          : undefined,
    });
    renderAdd();
    await enterPrivate(SECRET);
    await waitFor(() => expect(app()).toBeChecked());
    await check();
    await screen.findByText(/has no access to this repository/);

    await userEvent.click(screen.getByRole("radio", { name: "Access token" }));
    expect(screen.queryByText(/has no access/)).toBeNull();
    await userEvent.type(secretBox() as HTMLInputElement, TOKEN);
    await check();
    expect(await screen.findByLabelText("Library ID")).toHaveValue("/acme/secret");
    expect(checks(calls).at(-1)?.credential).toEqual({ kind: "token", token: TOKEN });

    // The app needs no secret: the typed one is gone, and what it opened is checked again.
    await userEvent.click(screen.getByRole("radio", { name: "GitHub App" }));
    expect(screen.queryByLabelText("Library ID")).toBeNull();
    await userEvent.click(screen.getByRole("radio", { name: "Access token" }));
    expect(secretBox()).toHaveValue("");
  });

  it("follows the app through GitHub: installed there, checked, uninstalled again", async () => {
    let place = MISSING;
    serve({ place: () => place });
    renderAdd();
    await enterPrivate(DOCS);
    expect(await screen.findByRole("link", { name: /Install on GitHub/ })).toBeVisible();
    expect(steps()).toHaveLength(3);
    expect(steps()[0]).toHaveTextContent(/Connect the app\W*done.*Docs reader/i);
    expect(steps()[1]).toHaveTextContent(/isn't installed there\. Pick docs on GitHub/);
    expect(current()).toBe(1);

    place = INSTALLED;
    comeBack();
    await waitFor(() => expect(current()).toBe(2));
    expect(steps()[1]).toHaveTextContent(/Installed on this repository/);
    expect(screen.queryByRole("link", { name: /Install on GitHub/ })).toBeNull();

    await check();
    await screen.findByLabelText("Library ID");
    expect(current()).toBe(-1);
    expect(steps()[2]).toHaveTextContent(/ExactDocs can read it/);

    place = MISSING;
    comeBack();
    expect(await screen.findByRole("link", { name: /Install on GitHub/ })).toBeVisible();
    expect(current()).toBe(1);
  });

  it("asks about a whole address only, once typing rests", async () => {
    const calls = serve();
    renderAdd();
    await enterPrivate("https://github.com/acme");
    await waitFor(() => expect(app()).toBeChecked());
    await userEvent.type(await address(), "/docs");
    await screen.findByRole("link", { name: /Install on GitHub/ });
    const asked = calls.filter((c) => c.url.endsWith("/installation")).map((c) => c.body);
    expect(asked).toEqual([{ url: DOCS }]);
  });

  it("is chosen with the keyboard alone", async () => {
    serve();
    renderAdd();
    await enterPrivate(DOCS);
    await waitFor(() => expect(app()).toBeChecked());
    await userEvent.tab();
    expect(app()).toHaveFocus();
    await userEvent.keyboard("{ArrowRight}");
    expect(screen.getByRole("radio", { name: "Access token" })).toBeChecked();
    await userEvent.tab();
    expect(secretBox()).toHaveFocus();
  });

  it("asks for a token on another host, and for a key over ssh", async () => {
    serve();
    renderAdd();
    await enterPrivate(DOCS);
    await waitFor(() => expect(app()).toBeChecked());
    await userEvent.clear(await address());
    await userEvent.type(await address(), GITLAB);
    expect(app()).toBeNull();
    expect(screen.getByLabelText("Access token")).toHaveAttribute("type", "password");
    await userEvent.clear(await address());
    await userEvent.type(await address(), "git@github.com:acme/docs.git");
    expect(app()).toBeNull();
    expect(screen.getByLabelText("Deploy key")).toBeInTheDocument();
  });

  it("keeps a typed token when the address changes to one the app reads", async () => {
    serve();
    renderAdd();
    await enterPrivate(GITLAB);
    await userEvent.type(screen.getByLabelText("Access token"), TOKEN);
    await userEvent.clear(await address());
    await userEvent.type(await address(), DOCS);
    expect(app()).not.toBeChecked();
    expect(secretBox()).toHaveValue(TOKEN);
  });

  it("says why GitHub or the app itself failed, without the installation link", async () => {
    const codes = ["github_app_refused", "github_unavailable", "github_app_not_configured"];
    const calls = serve({ check: () => refusal(codes[checks(calls).length - 1] ?? "") });
    renderAdd();
    await enterPrivate(DOCS);
    await waitFor(() => expect(app()).toBeChecked());
    for (const words of [/refused the GitHub App's key/, /can't be reached/, /no GitHub App any/]) {
      await check();
      expect(await screen.findByText(words)).toBeInTheDocument();
    }
    expect(screen.queryByRole("link", { name: /Install on GitHub/ })).toBeNull();
  });

  it("still lets the repository be checked when GitHub can't say where the app is", async () => {
    const calls = serve({ place: () => refusal("github_unavailable") });
    renderAdd();
    await enterPrivate(DOCS);
    expect(await screen.findByText(/can't say right now whether it is installed/)).toBeVisible();
    await check();
    expect(await screen.findByLabelText("Library ID")).toHaveValue("/acme/docs");
    expect(checks(calls)).toEqual([{ url: DOCS, credential: APP }]);
  });

  it("offers the app when a repository turns out to be private", async () => {
    serve({ check: () => refusal("repository_auth_required") });
    renderAdd();
    await userEvent.type(await address(), DOCS);
    await check();
    expect(await screen.findByText(/read it with the GitHub App/)).toBeInTheDocument();
    expect(app()).toBeChecked();
  });

  it("speaks Polish", async () => {
    setPreferences({ language: "pl" });
    serve({ check: () => refusal("github_app_no_access") });
    renderAdd();
    await enterPrivate(SECRET);
    expect(await screen.findByRole("group", { name: "Jak ExactDocs je odczytuje" })).toBeVisible();
    expect(screen.getByRole("radio", { name: "Token dostępu" })).not.toBeChecked();
    await userEvent.click(screen.getByRole("button", { name: "Sprawdź repozytorium" }));
    expect(await screen.findByText(/nie ma dostępu do tego repozytorium/)).toBeInTheDocument();
    expect(
      await screen.findByRole("link", { name: /Zainstaluj na GitHubie/ }),
    ).toHaveAccessibleName(/nowej karcie/);
  });
});

describe("the form without the GitHub App", () => {
  const today = async () => {
    await enterPrivate(DOCS);
    expect(await screen.findByLabelText("Access token")).toHaveAttribute("type", "password");
    expect(screen.queryAllByRole("radio")).toEqual([]);
  };

  it("is as before for someone who is not an instance admin, and asks nothing about the app", async () => {
    const calls = serve();
    renderAdd(false);
    await today();
    expect(calls.filter((c) => c.url.includes("github-app"))).toEqual([]);
  });

  it("is as before when the server can't say whether it has one", async () => {
    serve({ app: () => ({ status: 500, body: {} }) });
    renderAdd();
    await today();
  });

  it("gives anyone but an admin the token's box alone", async () => {
    serve({ app: none });
    renderAdd(false);
    await today();
    expect(screen.queryByRole("button", { name: "Leave for GitHub" })).toBeNull();
  });
});

describe("connecting an app from the form", () => {
  const leave = () => screen.queryByRole("button", { name: "Leave for GitHub" });

  it("offers the app and a token side by side where an app would help", async () => {
    const calls = serve({ app: none });
    renderAdd();
    await enterPrivate(GITLAB);
    expect(screen.queryAllByRole("radio")).toEqual([]);
    await userEvent.clear(await address());
    await userEvent.type(await address(), DOCS);
    // As before there was an app, until it is chosen: a token, and no question to GitHub.
    expect(app()).not.toBeChecked();
    expect(secretBox()).toBeVisible();
    await new Promise((later) => setTimeout(later, 2 * PLACE_DEBOUNCE_MS));
    expect(calls.some((c) => c.url.endsWith("/installation"))).toBe(false);

    await userEvent.click(app() as HTMLElement);
    expect(leave()).toBeVisible();
    expect(secretBox()).toBeNull();
    await waitFor(() => expect(calls.some((c) => c.url.endsWith("/installation"))).toBe(true));

    // Nothing can be checked with an app that isn't there: the choice says what to do.
    await check();
    expect(app()).toHaveFocus();
    expect(app()).toHaveAccessibleDescription(/Connect the GitHub App below first/);
    expect(checks(calls)).toEqual([]);

    await userEvent.click(screen.getByRole("radio", { name: "Access token" }));
    expect(leave()).toBeNull();
    await userEvent.type(secretBox() as HTMLInputElement, TOKEN);
    await check();
    expect(await screen.findByLabelText("Library ID")).toHaveValue("/acme/docs");
    expect(checks(calls)).toEqual([{ url: DOCS, credential: { kind: "token", token: TOKEN } }]);
  });

  it("starts with the address again after GitHub, once", async () => {
    let connected = false;
    serve({ app: () => (connected ? some() : none()) });
    const first = renderAdd();
    await enterPrivate(DOCS);
    await userEvent.click(await screen.findByRole("radio", { name: "GitHub App" }));
    await userEvent.click(await screen.findByRole("button", { name: "Leave for GitHub" }));
    first.unmount();

    connected = true;
    const second = renderAdd();
    expect(await address()).toHaveValue(DOCS);
    expect(await screen.findByRole("radio", { name: "GitHub App" })).toBeChecked();
    expect(leave()).toBeNull();
    second.unmount();

    renderAdd();
    expect(await address()).toHaveValue("");
    expect(screen.getByRole("checkbox")).not.toBeChecked();
  });

  it("takes a private repository from the list, ready for the check", async () => {
    const calls = serve({ place: () => INSTALLED });
    renderAdd();
    await userEvent.click(await screen.findByRole("button", { name: "Pick a private one" }));
    expect(await address()).toHaveValue(DOCS);
    await waitFor(() => expect(document.getElementById("url")).toHaveFocus());
    expect(screen.getByRole("checkbox")).toBeChecked();
    await waitFor(() => expect(app()).toBeChecked());

    await userEvent.keyboard("{Enter}");
    expect(await screen.findByLabelText("Library ID")).toHaveValue("/acme/docs");
    expect(checks(calls)).toEqual([{ url: DOCS, credential: { kind: "github_app" } }]);
    expect(screen.queryByRole("button", { name: "Pick a private one" })).toBeNull();
  });

  it("needs no app for a public one, and forgets what was typed for another", async () => {
    const calls = serve();
    renderAdd();
    await enterPrivate("https://gitlab.com/acme/other");
    await userEvent.type(secretBox() as HTMLInputElement, TOKEN);
    await userEvent.click(screen.getByRole("button", { name: "Pick a public one" }));
    expect(await address()).toHaveValue(DOCS);
    expect(screen.getByRole("checkbox")).not.toBeChecked();
    await check();
    await screen.findByLabelText("Library ID");
    expect(checks(calls)).toEqual([{ url: DOCS }]);
  });

  it.each([true, false])(
    "starts with a repository of an app's list (private: %s)",
    async (given) => {
      serve();
      keepAddress(DOCS, given);
      renderAdd();
      expect(await address()).toHaveValue(DOCS);
      expect((screen.getByRole("checkbox") as HTMLInputElement).checked).toBe(given);
    },
  );

  it("keeps no address that holds a password", async () => {
    serve({ app: none });
    const first = renderAdd();
    await enterPrivate("https://ada:hunter2@github.com/acme/docs");
    await userEvent.click(await screen.findByRole("radio", { name: "GitHub App" }));
    await userEvent.click(await screen.findByRole("button", { name: "Leave for GitHub" }));
    expect(JSON.stringify({ ...sessionStorage })).not.toContain("hunter2");
    first.unmount();
    renderAdd();
    expect(await address()).toHaveValue("");
  });

  it("asks for an app of its own for another organization, then uses it", async () => {
    let place: object = NEEDS_ONE;
    const calls = serve({ place: (url) => (url.includes("umbrella") ? place : INSTALLED) });
    renderAdd();
    await enterPrivate(DOCS);
    await waitFor(() => expect(current()).toBe(2));
    expect(leave()).toBeNull();

    await userEvent.clear(await address());
    await userEvent.type(await address(), "https://github.com/umbrella/handbook");
    expect(await screen.findByText(/Repositories of umbrella need an app/)).toBeVisible();
    expect(current()).toBe(0);
    expect(leave()).toBeVisible();
    expect(screen.getByText("For umbrella, an organization")).toBeVisible();
    await check();
    expect(app()).toHaveAccessibleDescription(/Connect the GitHub App below first/);
    expect(checks(calls)).toEqual([]);

    place = { ...MISSING, app: "Umbrella reader" };
    comeBack();
    await waitFor(() => expect(current()).toBe(1));
    expect(steps()[0]).toHaveTextContent(/Umbrella reader/);
    expect(leave()).toBeNull();
  });

  it.each([
    ["deleted", /Docs reader was deleted on GitHub\. Connect another/],
    ["refused", /GitHub refuses the key of Docs reader/],
  ])("goes back to the first step when the app is lost (%s)", async (lost_because, words) => {
    serve({ place: () => ({ ...NEEDS_ONE, lost: "Docs reader", lost_because }) });
    renderAdd();
    await enterPrivate(DOCS);
    expect(await screen.findByText(words)).toBeVisible();
    expect(current()).toBe(0);
    expect(leave()).toBeVisible();
    expect(screen.queryByRole("link", { name: /Install on GitHub/ })).toBeNull();
  });

  it("finds out at the check that the app was deleted meanwhile", async () => {
    let gone = false;
    serve({
      place: () =>
        gone ? { ...NEEDS_ONE, lost: "Docs reader", lost_because: "deleted" } : INSTALLED,
      check: () => refusal("github_app_gone"),
    });
    renderAdd();
    await enterPrivate(DOCS);
    await waitFor(() => expect(current()).toBe(2));
    expect(leave()).toBeNull();
    gone = true;
    await check();
    expect(await screen.findByRole("button", { name: "Leave for GitHub" })).toBeVisible();
    expect(screen.getByText(/GitHub no longer has this server's GitHub App/)).toBeVisible();
  });

  it("moves on to the choice once an app is connected there", async () => {
    serve({ app: none });
    renderAdd();
    await enterPrivate(DOCS);
    await userEvent.click(await screen.findByRole("radio", { name: "GitHub App" }));
    await userEvent.click(await screen.findByRole("button", { name: "Connected here" }));
    expect(app()).toHaveFocus();
    expect(await address()).toHaveValue(DOCS);
  });
});
