import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import { Suspense } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { resetPreferences, setPreferences } from "@/shared/lib/preferences";
import { TestRouter } from "@/shared/lib/test-router";
import { TooltipProvider } from "@/shared/ui/tooltip";
import { BrowsePage } from "./browse-page";
import { BrowseSkeleton } from "./browse-skeleton";

const library = {
  id: "/acme/payments",
  title: "Acme Payments",
  description: "",
  source_url: "https://github.com/acme/payments",
  host: "github",
  default_branch: "main",
  default_pinned: false,
  settings: {},
  versions: [
    {
      ref: "v1.4.0",
      kind: "tag",
      commit_sha: "2af418f7206a048fd5c2c0b4f06330b0dd48b0ff",
      imported_at: "2026-11-01T10:00:00Z",
      is_default: true,
    },
  ],
  default_version: "v1.4.0",
};

let shown: () => React.ReactNode = () => null;
let client: QueryClient;

function Wrapped() {
  return (
    <QueryClientProvider client={client}>
      <TooltipProvider>
        <Suspense fallback={null}>{shown()}</Suspense>
      </TooltipProvider>
    </QueryClientProvider>
  );
}

function show(page: () => React.ReactNode) {
  client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  shown = page;
  render(<TestRouter pages={{ "/": Wrapped }} />);
}

describe("the library page", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("leads with the shared breadcrumb: back to the libraries, then the library ID", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: string) => {
        const { pathname } = new URL(input, "http://test");
        if (pathname.endsWith("/articles"))
          return Response.json({ articles: [], next_cursor: null, total: 0 });
        if (pathname.endsWith("/tags")) return Response.json({ tags: [], truncated: false });
        return Response.json(library);
      }),
    );
    show(() => <BrowsePage owner="acme" repo="payments" search={{}} />);
    const crumbs = await screen.findByRole("navigation", { name: "Breadcrumb" });
    expect(within(crumbs).getByRole("link", { name: "Libraries" })).toHaveAttribute("href", "/");
    expect(within(crumbs).getByText("/acme/payments")).toHaveAttribute("aria-current", "page");
    // An imported version with no articles says so in the table's frame.
    expect(await screen.findByText("No articles.")).toBeInTheDocument();
    expect(screen.getByText(/The import found no documentation/)).toBeInTheDocument();
    // One way on for the tree and the table together.
    const jobs = screen.getAllByRole("link", { name: "Show its jobs" });
    expect(jobs).toHaveLength(1);
    expect(jobs[0]?.getAttribute("href")).toMatch(/^\/jobs\?.*payments.*v1\.4\.0/);
  });

  it("puts the library's logo beside its title, and only there", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: string) => {
        const { pathname } = new URL(input, "http://test");
        if (pathname.endsWith("/articles"))
          return Response.json({ articles: [], next_cursor: null, total: 0 });
        if (pathname.endsWith("/tags")) return Response.json({ tags: [], truncated: false });
        return Response.json({ ...library, logo: "0123456789abcdef" });
      }),
    );
    show(() => <BrowsePage owner="acme" repo="payments" search={{}} />);
    const header = (await screen.findByRole("heading", { level: 1 })).closest("header");
    if (!header) throw new Error("no header");
    const logos = header.querySelectorAll("img");
    expect(logos).toHaveLength(1);
    expect(logos[0]).toHaveAttribute(
      "src",
      "/api/v1/libraries/acme/payments/logo?v=0123456789abcdef",
    );
    expect(logos[0]).toHaveAttribute("alt", "");
    // Not in the breadcrumb: the mark beside the title says it once.
    expect(screen.getByRole("navigation", { name: "Breadcrumb" }).querySelector("img")).toBeNull();
  });

  it("keeps the coloured monogram in the header with logos turned off", async () => {
    setPreferences({ library_logos: false });
    vi.stubGlobal(
      "fetch",
      vi.fn(async () =>
        Response.json({
          ...library,
          versions: [],
          default_version: null,
          logo: "0123456789abcdef",
        }),
      ),
    );
    show(() => <BrowsePage owner="acme" repo="payments" search={{}} />);
    const header = (await screen.findByRole("heading", { level: 1 })).closest("header");
    expect(header?.querySelector("img")).toBeNull();
    expect(header).toHaveTextContent("PA");
    resetPreferences();
  });

  it("says nothing is imported yet, with an icon", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => Response.json({ ...library, versions: [], default_version: null })),
    );
    show(() => <BrowsePage owner="acme" repo="payments" search={{}} />);
    const empty = await screen.findByText("Nothing imported yet");
    expect(empty.closest("div")?.parentElement?.querySelector("svg")).not.toBeNull();
    expect(screen.getByRole("link", { name: "Show its jobs" }).getAttribute("href")).toMatch(
      /^\/jobs\?library=[^&]*payments$/,
    );
  });

  it("waits in its final layout: a busy page with a heading that says it loads", async () => {
    show(() => <BrowseSkeleton />);
    expect(await screen.findByRole("main")).toHaveAttribute("aria-busy", "true");
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Loading the library");
  });
});
