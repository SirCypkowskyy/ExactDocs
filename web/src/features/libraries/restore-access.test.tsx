import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { RestoreAccess } from "./index";
import { appAddress } from "./model/connect-app";

const INSTALL = "https://github.com/apps/docs-reader/installations/new";
const NEEDS_ONE = {
  installed: false,
  suspended: false,
  app: null,
  page: null,
  lost: null,
  lost_because: null,
  organization: true,
};
const MISSING = { ...NEEDS_ONE, app: "Docs reader", page: INSTALL, organization: null };
const INSTALLED = { ...MISSING, installed: true };

/** A library's page on a server whose answer about the repository is `now.place`. */
function renderRestore(
  now: { place: object },
  { lost = false, refusals = 0, returned = false, url = "", apps = [] as string[] } = {},
) {
  const asked: unknown[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (to: string, init?: RequestInit) => {
      if (to.endsWith("/v1/github-apps")) {
        return Response.json({ apps: apps.map((base_url) => ({ base_url })) });
      }
      const { url: about, library } = JSON.parse(String(init?.body));
      expect(library).toBe("/acme/docs");
      asked.push(about);
      return Response.json(now.place);
    }),
  );
  const onResync = vi.fn();
  const client = new QueryClient();
  const page = (refused: number) => (
    <QueryClientProvider client={client}>
      <RestoreAccess
        library="/acme/docs"
        url={url || "https://github.com/acme/docs"}
        lost={lost}
        refusals={refused}
        returned={returned}
        onResync={onResync}
        connectApp={({ account, baseUrl }) => (
          <p>
            Connect one for {account?.name} on {baseUrl}
          </p>
        )}
      />
    </QueryClientProvider>
  );
  const { rerender } = render(page(refusals));
  return { asked, onResync, refuse: (times: number) => rerender(page(times)) };
}

const current = () =>
  screen.getAllByRole("listitem").findIndex((step) => step.getAttribute("aria-current") === "step");
const comeBack = () => act(() => window.dispatchEvent(new Event("visibilitychange")));

afterEach(() => vi.unstubAllGlobals());

describe("the way back to a repository that no app reads any more", () => {
  it("says nothing while an app reads it", async () => {
    const { asked } = renderRestore({ place: INSTALLED });
    await waitFor(() => expect(asked).toHaveLength(1));
    expect(screen.queryByRole("list")).toBeNull();
  });

  it("connects an app, installs it and syncs, all in one place", async () => {
    const now = { place: NEEDS_ONE as object };
    const { onResync } = renderRestore(now);
    expect(await screen.findByText(/New commits can't be read/)).toBeInTheDocument();
    expect(screen.getByText("Connect one for acme on https://github.com")).toBeInTheDocument();
    expect(current()).toBe(0);

    now.place = MISSING;
    await comeBack();
    expect(await screen.findByRole("link", { name: /Install on GitHub/ })).toHaveAttribute(
      "href",
      INSTALL,
    );
    expect(screen.queryByText(/^Connect one for/)).toBeNull();
    expect(screen.queryByRole("button", { name: "Re-sync now" })).toBeNull();

    now.place = INSTALLED;
    await comeBack();
    const sync = await screen.findByRole("button", { name: "Re-sync now" });
    expect(current()).toBe(2);
    expect(screen.queryByText(/New commits can't be read/)).toBeNull();
    await userEvent.click(sync);
    expect(onResync).toHaveBeenCalledOnce();
    // It has not read anything yet: the steps stay until the page says so.
    expect(screen.getByRole("list")).toBeInTheDocument();
  });

  it("connects the app again after the server's secret key changed", async () => {
    renderRestore({ place: { ...NEEDS_ONE, lost_because: "unreadable" } }, { refusals: 1 });
    expect(await screen.findByText(/secret key has changed.*Connect it again/)).toBeInTheDocument();
    expect(screen.getByText("Connect one for acme on https://github.com")).toBeInTheDocument();
  });

  it("says when someone suspended the app, and links to where that is undone", async () => {
    renderRestore({ place: { ...MISSING, suspended: true } });
    const resume = await screen.findByRole("link", { name: /Unsuspend on GitHub/ });
    expect(resume).toHaveAttribute("href", INSTALL);
    expect(screen.getByText(/It is suspended there/)).toBeInTheDocument();
    expect(screen.queryByText(/isn't installed there/)).toBeNull();
  });

  it("offers the sync when the app was refused last time and reads it again now", async () => {
    renderRestore({ place: INSTALLED }, { lost: true });
    expect(await screen.findByRole("button", { name: "Re-sync now" })).toBeInTheDocument();
  });

  it("says why a sync was refused although the app is installed, until that changes", async () => {
    const now = { place: INSTALLED as object };
    const { refuse } = renderRestore(now, { lost: true });
    await screen.findByRole("button", { name: "Re-sync now" });
    expect(screen.queryByRole("alert")).toBeNull(); // that refusal may be from before

    refuse(1);
    expect(screen.getByRole("alert")).toHaveTextContent(/GitHub still refused it.*Contents/);
    expect(screen.getByRole("link", { name: /Open the app on GitHub/ })).toHaveAttribute(
      "href",
      INSTALL,
    );
    expect(screen.getByRole("button", { name: "Re-sync now" })).toBeInTheDocument();

    now.place = MISSING;
    await comeBack();
    expect(await screen.findByText(/New commits can't be read/)).toBeInTheDocument();
    now.place = INSTALLED; // installed after the refusal, which it explains
    await comeBack();
    await screen.findByRole("button", { name: "Re-sync now" });
    expect(screen.queryByRole("alert")).toBeNull();
    refuse(2);
    expect(screen.getByRole("alert")).toBeInTheDocument();
  });

  it("offers the sync after coming back from GitHub, also when an app reads it by then", async () => {
    renderRestore({ place: INSTALLED }, { returned: true });
    expect(await screen.findByRole("button", { name: "Re-sync now" })).toBeInTheDocument();
  });

  it("connects an app for a library added over SSH on the GitHub of that host", async () => {
    const url = "ssh://git@git.acme.test:2222/acme/docs.git";
    const apps = ["https://github.com", "https://git.acme.test:8443"];
    const { asked } = renderRestore({ place: NEEDS_ONE }, { url, apps });
    expect(
      await screen.findByText("Connect one for acme on https://git.acme.test:8443"),
    ).toBeInTheDocument();
    expect(asked).toEqual([url]); // the server knows which app that is
  });

  it("knows the https address of a library added over SSH", () => {
    expect(appAddress("git@github.com:acme/docs.git")).toBe("https://github.com/acme/docs.git");
    for (const ssh of ["ssh://git@git.acme.test:2222", "ssh://git.acme.test"]) {
      expect(appAddress(`${ssh}/acme/docs`)).toBe("https://git.acme.test/acme/docs");
    }
    expect(appAddress("https://github.com/acme/docs")).toBe("https://github.com/acme/docs");
  });
});
