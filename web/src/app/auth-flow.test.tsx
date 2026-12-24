import { QueryClientProvider } from "@tanstack/react-query";
import { createMemoryHistory, RouterProvider } from "@tanstack/react-router";
import { act, cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { createQueryClient } from "./query-client";
import { createAppRouter } from "./router";

const account = { id: "1", username: "ada", role: "admin" };
const json = (body: unknown, status = 200) => Response.json(body, { status });

type Handler = (url: string, init?: RequestInit) => Response | Promise<Response>;

function mount(path: string, handler: Handler) {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init?: RequestInit) => handler(url, init)),
  );
  const client = createQueryClient();
  client.setDefaultOptions({ queries: { retry: false } });
  const router = createAppRouter(client, createMemoryHistory({ initialEntries: [path] }));
  render(
    <QueryClientProvider client={client}>
      <RouterProvider router={router} />
    </QueryClientProvider>,
  );
  return { client, router };
}

const signedIn = { state: "signed_in", account };
const signedOut = { state: "signed_out" };
const libraries = { libraries: [] };

describe("the session guard", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("sends a signed-out visitor to sign-in and remembers where they were going", async () => {
    const { router } = mount("/account", (url) => json(url.endsWith("/session") ? signedOut : {}));
    expect(await screen.findByRole("heading", { name: "Sign in" })).toBeInTheDocument();
    expect(router.state.location.search).toEqual({ next: "/account" });
  });

  it("sends everyone to setup on a fresh server", async () => {
    mount("/sign-in", () => json({ state: "setup_required" }));
    expect(await screen.findByRole("heading", { name: "Create the admin account" })).toBeVisible();
  });

  it("keeps a signed-in visitor out of the auth pages", async () => {
    mount("/sign-in", (url) => json(url.endsWith("/libraries") ? libraries : signedIn));
    expect(await screen.findByRole("heading", { name: "Libraries" })).toBeInTheDocument();
  });

  it("keeps the Libraries tab lit on the add-library screen, and only there", async () => {
    const api = (url: string) =>
      json(
        url.includes("/tokens?")
          ? { tokens: [], next_cursor: null, total: 0 }
          : url.endsWith("/libraries")
            ? libraries
            : signedIn,
      );
    mount("/libraries/new", api);
    const nav = await screen.findByRole("navigation", { name: "Main" });
    const tab = within(nav).getByRole("link", { name: "Libraries" });
    expect(tab).toHaveAttribute("aria-current", "page");
    cleanup();
    mount("/account", api);
    expect(await screen.findByRole("link", { name: "Libraries" })).not.toHaveAttribute(
      "aria-current",
    );
  });

  it("obeys the gate on unknown addresses before saying not found", async () => {
    mount("/nothing/here", () => json(signedOut));
    expect(await screen.findByRole("heading", { name: "Sign in" })).toBeInTheDocument();
  });

  it("shows not found to a signed-in visitor", async () => {
    mount("/nothing/here", () => json(signedIn));
    expect(await screen.findByRole("heading", { name: "Page not found" })).toBeInTheDocument();
  });

  it("shows the users page to an operator and nothing to anyone else", async () => {
    const api = (state: unknown) => (url: string) =>
      json(url.endsWith("/users") ? { users: [] } : url.endsWith("/libraries") ? libraries : state);
    mount("/users", api(signedIn));
    expect(await screen.findByRole("heading", { name: "Users" })).toBeInTheDocument();
    // Users lives in the Admin panel: the trigger is lit, and the open panel marks the page.
    const nav = screen.getByRole("navigation", { name: "Main" });
    const admin = within(nav).getByRole("button", { name: "Admin" });
    expect(admin).toHaveAttribute("data-active", "true");
    await userEvent.setup().click(admin);
    expect(await within(nav).findByRole("link", { name: /^Users/ })).toHaveAttribute(
      "aria-current",
      "page",
    );
    cleanup();
    const member = { state: "signed_in", account: { id: "2", username: "bob", role: "user" } };
    mount("/users", api(member));
    expect(await screen.findByRole("heading", { name: "Page not found" })).toBeInTheDocument();
    expect(
      within(screen.getByRole("navigation", { name: "Main" })).queryByRole("button", {
        name: "Admin",
      }),
    ).not.toBeInTheDocument();
  });

  it("offers no way to sign up", async () => {
    mount("/sign-in", () => json(signedOut));
    expect(await screen.findByRole("heading", { name: "Sign in" })).toBeInTheDocument();
    expect(screen.queryByText(/sign up|register|create (an )?account/i)).not.toBeInTheDocument();
  });

  it("returns to sign-in when the session ends while a page is open", async () => {
    const { client, router } = mount("/account", (url) =>
      json(url.includes("/tokens?") ? { tokens: [], next_cursor: null, total: 0 } : signedIn),
    );
    expect(await screen.findByRole("heading", { name: "Account" })).toBeInTheDocument();
    await act(async () => client.setQueryData(["session"], signedOut));
    await waitFor(() => expect(router.state.location.pathname).toBe("/sign-in"));
    expect(router.state.location.search).toEqual({ next: "/account" });
  });

  it("signs out from the account page and lands on sign-in without a return address", async () => {
    const { router } = mount("/account", (_url, init) =>
      init?.method === "DELETE"
        ? new Response(null, { status: 204 })
        : json(_url.includes("/tokens?") ? { tokens: [], next_cursor: null, total: 0 } : signedIn),
    );
    await screen.findByRole("heading", { name: "Account" });
    const { default: userEvent } = await import("@testing-library/user-event");
    // jsdom ignores CSS, so both the header button (sm and up) and the page one (phones) are present
    await userEvent.click(
      screen.getAllByRole("button", { name: "Sign out" }).at(-1) as HTMLElement,
    );
    await waitFor(() => expect(router.state.location.pathname).toBe("/sign-in"));
    expect(router.state.location.search).toEqual({});
  });
});

describe("route errors", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("offers a retry when the server cannot be reached", async () => {
    mount("/sign-in", () => {
      throw new TypeError("offline");
    });
    expect(await screen.findByRole("heading", { name: "Can't reach the server" })).toBeVisible();
    expect(screen.getByRole("button", { name: "Try again" })).toBeVisible();
    expect(document.title).toBe("Can't reach the server - ExactDocs");
  });

  it("asks the server again on Try again, and shows the page once it answers", async () => {
    let healthy = false;
    mount("/", (url) => {
      if (!url.includes("/libraries?")) return json(signedIn);
      return healthy
        ? json({ libraries: [], next_cursor: null, total: 0 })
        : json({ error: "internal", detail: "boom", fields: [] }, 500);
    });
    expect(
      await screen.findByRole("heading", { name: "This page couldn't be loaded" }),
    ).toBeVisible();
    expect(screen.getByRole("alert")).toHaveTextContent("error 500");
    // The shell stays: only the page failed.
    expect(screen.getByRole("navigation", { name: "Main" })).toBeInTheDocument();
    healthy = true;
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByRole("heading", { name: "Libraries" })).toBeInTheDocument();
  });

  it("names the failed request, on a page and on a form", async () => {
    const boom = { error: "internal_error", detail: "boom", request_id: "9f2c4e6a8b0d1f35" };
    mount("/", (url) => (url.includes("/libraries?") ? json(boom, 500) : json(signedIn)));
    expect(await screen.findByRole("alert")).toHaveTextContent("Request ID: 9f2c4e6a8b0d1f35");
    expect(screen.getByRole("button", { name: "Copy request ID" })).toBeVisible();
    cleanup();
    mount("/sign-in", (_, init) => (init?.method === "POST" ? json(boom, 500) : json(signedOut)));
    await userEvent.type(await screen.findByLabelText("Username"), "ada");
    await userEvent.type(screen.getByLabelText("Password"), "correct horse battery");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByText("9f2c4e6a8b0d1f35")).toBeVisible();
  });

  it("asks for the session again from an unknown address", async () => {
    let healthy = false;
    mount("/nothing/here", () => (healthy ? json(signedIn) : json({ error: "internal" }, 500)));
    expect(await screen.findByRole("alert")).toHaveTextContent("error 500");
    healthy = true;
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByRole("heading", { name: "Page not found" })).toBeInTheDocument();
  });

  it("keeps the shell while the server is down, and leaves once a page's data says 401", async () => {
    let answer = (url: string) =>
      json(url.includes("/tokens?") ? { tokens: [], next_cursor: null, total: 0 } : signedIn);
    const { client, router } = mount("/account", (url) => answer(url));
    await screen.findByRole("heading", { name: "Account" });
    answer = () => json({ error: "internal" }, 503);
    await client.invalidateQueries({ queryKey: ["session"], refetchType: "none" });
    await act(() => router.navigate({ to: "/" }));
    expect(router.state.location.pathname).toBe("/");
    expect(screen.getByRole("navigation", { name: "Main" })).toBeInTheDocument();
    expect(await screen.findByRole("alert")).toHaveTextContent("error 503");
    answer = (url) =>
      url.endsWith("/session")
        ? json(signedOut)
        : json({ error: "not_authenticated", detail: "no session", fields: [] }, 401);
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    await waitFor(() => expect(router.state.location.pathname).toBe("/sign-in"));
  });

  it("says in the user menu that signing out failed", async () => {
    mount("/account", (url, init) =>
      init?.method === "DELETE"
        ? json({ error: "internal" }, 500)
        : json(url.includes("/tokens?") ? { tokens: [], next_cursor: null, total: 0 } : signedIn),
    );
    await screen.findByRole("heading", { name: "Account" });
    await userEvent.click(screen.getByRole("button", { name: /ada/ }));
    const menu = await screen.findByRole("menu");
    await userEvent.click(within(menu).getByRole("menuitem", { name: "Sign out" }));
    expect(await within(menu).findByRole("alert")).toHaveTextContent("Couldn't sign out.");
  });

  const page = (url: string) =>
    json(
      url.includes("/tokens?")
        ? { tokens: [], next_cursor: null, total: 0 }
        : url.includes("/libraries?")
          ? { libraries: [], next_cursor: null, total: 0 }
          : url.endsWith("/jobs/latest")
            ? { jobs: [] }
            : signedIn,
    );

  it("goes to sign-in once on a 401 while the cached session is fresh, and keeps the address", async () => {
    let refused = 0;
    const providers = [{ id: "github", name: "GitHub", kind: "github" }];
    const { client, router } = mount("/?q=pay", (url) => {
      // The cached answer: the session ends right after it.
      if (url.endsWith("/session")) return json({ ...signedIn, providers });
      if (url.includes("/libraries?")) refused++;
      return json({ error: "not_authenticated", detail: "no session", fields: [] }, 401);
    });
    expect(await screen.findByRole("heading", { name: "Sign in" })).toBeInTheDocument();
    await act(() => new Promise((done) => setTimeout(done, 100)));
    expect(router.state.location.pathname).toBe("/sign-in");
    expect(router.state.location.search).toEqual({ next: "/?q=pay" });
    expect(refused).toBe(1);
    expect(client.getQueryData(["session"])).toEqual({ state: "signed_out", providers });
  });

  it.each([
    ["signed out", () => json(signedOut), "Sign in"],
    ["a 401", () => json({ error: "not_authenticated" }, 401), "Sign in"],
    ["setup required", () => json({ state: "setup_required" }), "Create the admin account"],
  ])("opens the next page at once, and leaves when the check says %s", async (_, answer, title) => {
    let reply: (response: Response) => void = () => {};
    let asked = false;
    const { client, router } = mount("/account", (url) => {
      if (!url.endsWith("/session")) return page(url);
      if (!asked) return json(signedIn);
      return new Promise<Response>((done) => {
        reply = done;
      });
    });
    await screen.findByRole("heading", { name: "Account" });
    asked = true;
    await client.invalidateQueries({ queryKey: ["session"], refetchType: "none" });
    await act(() => router.navigate({ to: "/" }));
    expect(await screen.findByRole("heading", { name: "Libraries" })).toBeInTheDocument();
    await act(async () => reply(answer()));
    expect(await screen.findByRole("heading", { name: title })).toBeInTheDocument();
  });

  it("stays signed out when a check asked before it answers later", async () => {
    let reply: (response: Response) => void = () => {};
    let slow = false;
    const { client, router } = mount("/account", (url, init) => {
      if (init?.method === "DELETE") return new Response(null, { status: 204 });
      if (!url.endsWith("/session")) return page(url);
      if (!slow) return json(signedIn);
      return new Promise<Response>((done) => {
        reply = done;
      });
    });
    await screen.findByRole("heading", { name: "Account" });
    slow = true;
    void client.invalidateQueries({ queryKey: ["session"] });
    await userEvent.click(screen.getByRole("button", { name: /ada/ }));
    await userEvent.click(await screen.findByRole("menuitem", { name: "Sign out" }));
    expect(await screen.findByRole("heading", { name: "Sign in" })).toBeInTheDocument();
    await act(async () => reply(json(signedIn)));
    expect(client.getQueryData(["session"])).toMatchObject({ state: "signed_out" });
    expect(router.state.location.pathname).toBe("/sign-in");
  });

  it("sends a 401 from a page's own data to sign-in", async () => {
    const { router } = mount("/", (url) =>
      url.includes("/libraries?")
        ? json({ error: "not_authenticated", detail: "no session", fields: [] }, 401)
        : json(signedIn),
    );
    await waitFor(() => expect(router.state.location.pathname).toBe("/sign-in"));
  });
});

describe("account tabs", () => {
  afterEach(() => vi.unstubAllGlobals());

  const api = (url: string) =>
    json(
      url.includes("/tokens?")
        ? { tokens: [], next_cursor: null, total: 0 }
        : { ...signedIn, account: { ...account, has_password: true } },
    );

  it("opens the Sign-in tab from the URL, with the password form", async () => {
    mount("/account?tab=sign-in", api);
    const tab = await screen.findByRole("tab", { name: "Sign-in" });
    expect(tab).toHaveAttribute("aria-selected", "true");
    expect(await screen.findByRole("heading", { name: "Password" })).toBeInTheDocument();
    expect(screen.getByLabelText("Current password")).toBeInTheDocument();
  });

  it("keeps the chosen tab in the URL; API tokens stays the default without one", async () => {
    const { router } = mount("/account", api);
    const tokens = await screen.findByRole("tab", { name: "API tokens" });
    expect(tokens).toHaveAttribute("aria-selected", "true");
    await userEvent.click(screen.getByRole("tab", { name: "Sign-in" }));
    await waitFor(() => expect(router.state.location.search).toEqual({ tab: "sign-in" }));
    await userEvent.click(screen.getByRole("tab", { name: "API tokens" }));
    await waitFor(() => expect(router.state.location.search).toEqual({}));
  });
});
