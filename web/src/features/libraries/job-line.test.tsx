import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ImportProgress, JobLine } from "./index";

const job = (over: Record<string, unknown>) => ({
  id: "j1",
  kind: "refresh",
  library: "/acme/payments",
  version: "main",
  commit_sha: null,
  state: "running",
  done: 2,
  total: 5,
  problems: [],
  error: null,
  created_at: "2026-11-01T10:00:00Z",
  started_at: "2026-11-01T10:00:01Z",
  finished_at: null,
  ...over,
});

/** Answers the job with each reply in turn; the last one stays. */
function renderLine(...replies: (object | number)[]) {
  let asked = 0;
  const fetchMock = vi.fn(async () => {
    const reply = replies[Math.min(asked++, replies.length - 1)];
    return typeof reply === "number"
      ? Response.json({ error: "x", detail: "d", fields: [] }, { status: reply })
      : Response.json(reply);
  });
  vi.stubGlobal("fetch", fetchMock);
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={queryClient}>
      <JobLine jobId="j1" label="main" />
    </QueryClientProvider>,
  );
  return fetchMock;
}

afterEach(() => vi.unstubAllGlobals());

describe("a re-sync job line", () => {
  it("shows progress while the job runs and announces nothing yet", async () => {
    renderLine(job({}));
    expect(await screen.findByText("2 of 5 files")).toBeInTheDocument();
    expect(screen.getByRole("progressbar", { name: /main/ })).toBeInTheDocument();
    expect(screen.getByRole("status")).toBeEmptyDOMElement();
  });

  it("says how it ended, and announces it once", async () => {
    renderLine(job({ state: "succeeded", done: 5, finished_at: "2026-11-01T10:01:00Z" }));
    expect(await screen.findByText("5 files imported")).toBeInTheDocument();
    expect(screen.queryByRole("progressbar")).not.toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent("main: Import finished. 5 files imported");
  });

  it("shows why a job failed", async () => {
    renderLine(
      job({ state: "failed", error: "git fetch failed", finished_at: "2026-11-01T10:01:00Z" }),
    );
    expect(await screen.findByText(/Stopped after 2 of 5 files/)).toBeInTheDocument();
    expect(screen.getAllByText(/git fetch failed/).length).toBeGreaterThan(0);
  });
});

describe("a job line that stops hearing about its job", () => {
  const LATER = { timeout: 4000 };

  it("keeps the last count and says contact was lost, until an answer comes", async () => {
    renderLine(job({}), 500, job({ done: 3 }));
    expect(await screen.findByText("2 of 5 files")).toBeInTheDocument();
    expect(await screen.findByText(/Lost contact, retrying…/, {}, LATER)).toBeInTheDocument();
    expect(screen.getByRole("progressbar")).toBeInTheDocument();
    expect(await screen.findByText("3 of 5 files", {}, LATER)).toBeInTheDocument();
    expect(screen.queryByText(/Lost contact/)).not.toBeInTheDocument();
  });

  it("stops asking and leads to sign-in when the session ended", async () => {
    const fetchMock = renderLine(job({}), 401);
    const link = await screen.findByRole("link", { name: "Sign in" }, LATER);
    expect(link).toHaveAttribute("href", "/sign-in");
    expect(screen.getByText(/Its progress can't be shown\./)).toBeInTheDocument();
    expect(screen.queryByRole("progressbar")).not.toBeInTheDocument();
    const asked = fetchMock.mock.calls.length;
    await new Promise((r) => setTimeout(r, 1800));
    expect(fetchMock).toHaveBeenCalledTimes(asked);
  });

  it("says the progress is gone when the job is, even after it was shown", async () => {
    renderLine(job({}), 404);
    expect(await screen.findByText("2 of 5 files")).toBeInTheDocument();
    expect(await screen.findByText("Progress for main is gone.", {}, LATER)).toBeInTheDocument();
    expect(screen.queryByRole("progressbar")).not.toBeInTheDocument();
  });
});

describe("a re-processing job line", () => {
  it("counts versions, not files, while a library is re-processed", async () => {
    renderLine(job({ kind: "reprocess", done: 1, total: 2 }));
    expect(await screen.findByText("1 of 2 versions")).toBeInTheDocument();
    expect(
      screen.getByRole("progressbar", { name: "Re-processing progress for main" }),
    ).toBeInTheDocument();
  });

  it("says how a re-tag ended, in versions", async () => {
    renderLine(
      job({ kind: "retag", state: "succeeded", done: 2, finished_at: "2026-11-01T10:01:00Z" }),
    );
    expect(await screen.findByText("2 versions re-tagged")).toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent(
      "main: Re-tagging finished. 2 versions re-tagged.",
    );
  });

  it("names the versions a failed re-processing stopped at", async () => {
    renderLine(
      job({
        kind: "reprocess",
        state: "failed",
        done: 1,
        total: 2,
        error: "v1.3.0 could not be fetched",
        finished_at: "2026-11-01T10:01:00Z",
      }),
    );
    expect(await screen.findByText(/Stopped after 1 of 2 versions/)).toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent("Re-processing failed. v1.3.0");
  });

  it("says a re-processing that tried every version failed, without saying it stopped", async () => {
    renderLine(
      job({
        kind: "reprocess",
        state: "failed",
        done: 2,
        total: 2,
        error: "x",
        finished_at: "2026-11-01T10:01:00Z",
      }),
    );
    expect(
      await screen.findByText("Failed: all 2 versions tried, not every one could be re-processed"),
    ).toBeInTheDocument();
    expect(screen.queryByText(/Stopped after/)).not.toBeInTheDocument();
  });
});

describe("an import inside another page", () => {
  it("names the version, offers the page's own exit at once, and leaves the list link out", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => Response.json(job({ state: "queued", done: 0, total: 0 }))),
    );
    const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={queryClient}>
        <ImportProgress
          added={{
            library_id: "/acme/payments",
            ref: "v1.3.0",
            commit_sha: "a1b2c3d4e5f6",
            job_id: "j1",
          }}
          finish={<button type="button">Close</button>}
        />
      </QueryClientProvider>,
    );
    expect(
      await screen.findByRole("heading", { level: 3, name: /Importing v1.3.0/ }),
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Close" })).toBeInTheDocument();
    expect(screen.queryByText("Back to libraries")).not.toBeInTheDocument();
  });
});
