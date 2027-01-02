import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { resetPreferences, setPreferences } from "@/shared/lib/preferences";
import { TestRouter } from "@/shared/lib/test-router";
import { RepositoryPicker } from "./index";

const repository = (name: string, more = {}) => ({
  name,
  url: `https://github.com/${name}`,
  private: true,
  library: null,
  ...more,
});
const installation = (account: string, repositories: object[]) => ({
  account,
  page: `https://github.com/organizations/${account}/settings/installations/7`,
  every_repository: true,
  suspended: false,
  total: repositories.length,
  repositories,
});
const ACME = installation("acme", [
  repository("acme/api"),
  repository("acme/docs", { library: "/acme/docs" }),
  repository("acme/website", { private: false }),
]);
const UMBRELLA = installation("umbrella", [repository("umbrella/handbook")]);

/** A server whose apps, by client ID, read these installations; null: GitHub knows no such app. */
function serve(apps: Record<string, object[] | null>, more: object = {}) {
  const asked: string[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string) => {
      const path = url.replace("/api/v1/github-apps", "");
      asked.push(path);
      if (path === "") {
        const listed = Object.keys(apps).map((client_id) => ({
          client_id,
          base_url: client_id === "ghe" ? "https://git.example.com" : "https://github.com",
          owner: client_id === "b" ? "Umbrella" : "acme",
          organization: client_id === "b",
          unreadable: false,
          ...more,
        }));
        return Response.json({ apps: listed });
      }
      const installations = apps[path.split("/")[1] ?? ""];
      if (installations) return Response.json({ install_page: "https://x", installations });
      return Response.json({ error: "github_app_gone", detail: "", fields: [] }, { status: 422 });
    }),
  );
  return asked;
}

function renderPicker() {
  const onPick = vi.fn();
  render(
    <QueryClientProvider
      client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}
    >
      <TestRouter
        pages={{
          "/": () => <RepositoryPicker onPick={onPick} />,
          "/github-app": () => <p>The apps</p>,
        }}
      />
    </QueryClientProvider>,
  );
  return onPick;
}

const OPEN = "Or pick one that your GitHub App reads";
const open = async () => userEvent.click(await screen.findByRole("button", { name: OPEN }));
const options = () => screen.getAllByRole("option").map((option) => option.textContent?.trim());

beforeEach(() => setPreferences({ language: "en" }));
afterEach(() => {
  vi.unstubAllGlobals();
  resetPreferences();
});

describe("picking a repository the apps read", () => {
  it("asks GitHub only once it is opened, and lists all apps' repositories by account", async () => {
    const asked = serve({ b: [UMBRELLA], a: [ACME] });
    renderPicker();
    await screen.findByRole("button", { name: OPEN });
    expect(asked).toEqual([""]);

    await open();
    await screen.findByRole("option", { name: /handbook/ });
    expect(options()).toEqual(["api", "docs Already a library", "website", "handbook"]);
    expect(screen.getByRole("group", { name: "umbrella Organization" })).toBeInTheDocument();
    expect(screen.getByRole("group", { name: "acme Personal account" })).toBeInTheDocument();
  });

  it("finds one by typing, and hands it over with the keyboard alone", async () => {
    serve({ a: [ACME], b: [UMBRELLA] });
    const onPick = renderPicker();
    (await screen.findByRole("button", { name: OPEN })).focus();
    await userEvent.keyboard("{Enter}");
    await screen.findByRole("option", { name: /handbook/ });
    await userEvent.keyboard("umbrella/hand");
    await waitFor(() => expect(options()).toEqual(["handbook"]));
    await userEvent.keyboard("{Enter}");
    expect(onPick).toHaveBeenCalledExactlyOnceWith("https://github.com/umbrella/handbook", true);
    await waitFor(() => expect(screen.queryByRole("combobox")).toBeNull());
  });

  it("says which GitHub each is on when the apps are on several", async () => {
    const there = { url: "https://git.example.com/acme/api" };
    serve({ a: [ACME], ghe: [installation("acme", [repository("acme/api", there)])] });
    const onPick = renderPicker();
    await open();
    await screen.findByRole("group", { name: "acme git.example.com Personal account" });
    expect(
      screen.getByRole("group", { name: "acme github.com Personal account" }),
    ).toBeInTheDocument();
    await userEvent.keyboard("acme/api example");
    await waitFor(() => expect(options()).toEqual(["api"]));
    await userEvent.keyboard("{Enter}");
    expect(onPick).toHaveBeenCalledExactlyOnceWith(there.url, true);
  });

  it("tells a public repository from a private one", async () => {
    serve({ a: [ACME] });
    const onPick = renderPicker();
    await open();
    expect(await screen.findByRole("option", { name: "api Private" })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("option", { name: "website" }));
    expect(onPick).toHaveBeenCalledExactlyOnceWith("https://github.com/acme/website", false);
  });

  it("does not take one that is a library already", async () => {
    serve({ a: [ACME] });
    renderPicker();
    await open();
    const taken = await screen.findByRole("option", { name: /docs/ });
    expect(taken).toHaveAttribute("aria-disabled", "true");
  });

  it("lists what the other apps read when GitHub lost one", async () => {
    serve({ a: null, b: [UMBRELLA] });
    renderPicker();
    await open();
    expect(await screen.findByRole("option", { name: /handbook/ })).toBeInTheDocument();
  });

  it("says that there is nothing, and where that is changed", async () => {
    serve({ a: [] });
    renderPicker();
    await open();
    expect(
      await screen.findByText("GitHub lists no repositories for your apps."),
    ).toBeInTheDocument();
    await userEvent.click(screen.getByRole("link", { name: "Choose what the apps read" }));
    expect(await screen.findByText("The apps")).toBeInTheDocument();
  });

  it("gives the focus back when it is left with Escape", async () => {
    serve({ a: [ACME] });
    renderPicker();
    await open();
    await screen.findByRole("option", { name: /api/ });
    await userEvent.keyboard("{Escape}");
    await waitFor(() => expect(screen.getByRole("button", { name: OPEN })).toHaveFocus());
  });

  it("is not there without an app that can be used", async () => {
    const asked = serve({ a: [ACME] }, { unreadable: true });
    renderPicker();
    await waitFor(() => expect(asked).toEqual([""]));
    expect(screen.queryByRole("button")).toBeNull();
  });

  it("speaks Polish", async () => {
    setPreferences({ language: "pl" });
    serve({ a: [ACME] });
    renderPicker();
    await userEvent.click(
      await screen.findByRole("button", {
        name: "Lub wybierz z repozytoriów Twojej aplikacji GitHub App",
      }),
    );
    expect(await screen.findByRole("option", { name: "api Prywatne" })).toBeInTheDocument();
  });
});
