import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { toast } from "sonner";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { setPreferences } from "@/shared/lib/preferences";
import { TestRouter } from "@/shared/lib/test-router";
import { AddLibraryPage } from "./index";

/*
 * What the add form keeps, clears and announces from one step to the next. The requests, the
 * refusals and the import screen are in add-library, private and preview.test.tsx.
 */

const SHA = "a1b2c3d4e5f60718293a4b5c6d7e8f9012345678";
const ADDRESS = "https://github.com/acme/payments";
const refused = (status: number, error: string) =>
  Response.json({ error, detail: "x", fields: [] }, { status });

/** Answers every request of the form; `check`, `add` and `job` replace one answer. */
function serve(
  answers: {
    check?: () => Response | Promise<Response>;
    add?: () => Response | Promise<Response>;
    job?: () => string;
  } = {},
) {
  const checked = { host: "github", library_id: "/acme/payments", default_branch: "main" };
  const version = { ref: "main", ref_kind: "branch", commit_sha: SHA };
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string) => {
      if (url.endsWith("/v1/repositories/check")) {
        return answers.check?.() ?? Response.json(checked);
      }
      if (url.includes("/v1/repositories/refs")) {
        return Response.json({
          default_branch: "main",
          branches: [{ name: "main", commit_sha: SHA }],
          tags: [{ name: "v1.4.0", commit_sha: SHA }],
          truncated: false,
        });
      }
      if (url.endsWith("/v1/repositories/preview")) {
        return Response.json({
          ...version,
          files: ["docs/a.md"],
          total: 1,
          truncated: false,
          include_paths: null,
          exclude_paths: null,
          context7: null,
          context7_warning: null,
        });
      }
      if (url.endsWith("/v1/libraries")) {
        return (
          answers.add?.() ??
          Response.json({ ...version, library_id: "/acme/payments", job_id: "j1" }, { status: 201 })
        );
      }
      if (url.includes("/v1/jobs/j1")) {
        return Response.json({
          id: "j1",
          kind: "import",
          library: "/acme/payments",
          version: "main",
          commit_sha: SHA,
          state: answers.job?.() ?? "succeeded",
          done: 1,
          total: 1,
          problems: [],
          error: null,
          created_at: "2026-11-01T10:00:00Z",
          started_at: "2026-11-01T10:00:01Z",
          finished_at: "2026-11-01T10:01:00Z",
        });
      }
      return new Response("{}", { status: 404 });
    }),
  );
}

function renderAdd() {
  render(
    <QueryClientProvider
      client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}
    >
      <TestRouter
        pages={{ "/": () => <p>Libraries home</p>, "/libraries/new": AddLibraryPage }}
        start="/libraries/new"
      />
    </QueryClientProvider>,
  );
}

const address = () => screen.getByLabelText("Repository address");
const press = (name: string) => userEvent.click(screen.getByRole("button", { name }));

async function check() {
  await userEvent.type(await screen.findByLabelText("Repository address"), ADDRESS);
  await press("Check repository");
}

/** A checked address, with a tag chosen, both path boxes and one tag rule filled in. */
async function fillIn() {
  await check();
  await userEvent.selectOptions(await screen.findByLabelText("Version to import"), "tag:v1.4.0");
  await userEvent.click(screen.getByText("Choose files and tags"));
  await userEvent.type(screen.getByLabelText("Only these paths"), "docs/");
  await userEvent.type(screen.getByLabelText("Leave out"), "docs/old/");
  await press("Add a tag rule");
  await userEvent.type(screen.getByLabelText("Path for tag rule 1"), "docs/api/**");
  await userEvent.type(screen.getByLabelText("Tag for rule 1"), "api");
}

const details = () =>
  screen.getByText("Choose files and tags").closest("details") as HTMLDetailsElement;

/** An answer that waits for `release`. */
function held(answer: () => Response) {
  let open: () => void = () => {};
  const gate = new Promise<void>((resolve) => {
    open = resolve;
  });
  return {
    answer: () => gate.then(answer),
    release: () =>
      act(async () => {
        open();
        await gate;
        // The answer passes the HTTP client's own steps before the form hears of it.
        await new Promise((resolve) => setTimeout(resolve, 20));
      }),
  };
}

beforeEach(() => {
  vi.spyOn(toast, "success");
});

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
  act(() => setPreferences({ language: "en" }));
  localStorage.clear();
});

describe("the add form from step to step", () => {
  it("starts at the title and leaves focus on the button through a check", async () => {
    serve();
    renderAdd();
    const title = await screen.findByRole("heading", { level: 1, name: "Add a library" });
    expect(title).toHaveFocus();
    expect(document.title).toBe("Add a library - ExactDocs");
    await check();
    await screen.findByLabelText("Library ID");
    expect(screen.getByRole("button", { name: "Add library" })).toHaveFocus();
  });

  it("marks the step it is on until the import is done", async () => {
    let state = "running";
    serve({ job: () => state });
    renderAdd();
    const steps = await screen.findByRole("navigation", { name: "Steps" });
    const current = () => steps.querySelector("[aria-current=step]");
    expect(current()).toHaveTextContent("Check repository");
    await check();
    await screen.findByLabelText("Library ID");
    expect(current()).toHaveTextContent("Choose version");
    await press("Add library");
    await screen.findByRole("progressbar");
    expect(current()).toHaveTextContent("Reads and indexes it");
    state = "succeeded";
    await waitFor(() => expect(current()).toBeNull(), { timeout: 4000 });
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Import");
  });

  it("keeps the paths and rules for another address, and drops the chosen version", async () => {
    serve();
    renderAdd();
    await fillIn();
    await userEvent.type(address(), "-api");
    expect(screen.queryByLabelText("Only these paths")).not.toBeInTheDocument();
    await press("Check repository");
    expect(await screen.findByLabelText("Version to import")).not.toHaveValue("tag:v1.4.0");
    expect(details().open).toBe(true);
    expect(screen.getByLabelText("Only these paths")).toHaveValue("docs/");
    expect(screen.getByLabelText("Leave out")).toHaveValue("docs/old/");
    expect(screen.getByLabelText("Path for tag rule 1")).toHaveValue("docs/api/**");
    expect(screen.getByLabelText("Tag for rule 1")).toHaveValue("api");
  });

  it("empties every field for another library and moves to the address", async () => {
    serve();
    renderAdd();
    await fillIn();
    await press("Add library");
    await userEvent.click(await screen.findByRole("button", { name: "Add another" }));
    expect(address()).toHaveValue("");
    expect(address()).toHaveFocus();
    await check();
    expect(await screen.findByLabelText("Version to import")).not.toHaveValue("tag:v1.4.0");
    expect(details().open).toBe(false);
    expect(screen.getByLabelText("Only these paths")).toHaveValue("");
    expect(screen.getByLabelText("Leave out")).toHaveValue("");
    expect(screen.queryByLabelText("Path for tag rule 1")).not.toBeInTheDocument();
  });

  it("keeps what was typed when the language changes, and refuses in the new one", async () => {
    serve();
    renderAdd();
    await fillIn();
    await act(async () => setPreferences({ language: "pl" }));
    expect(document.getElementById("url")).toHaveValue(ADDRESS);
    expect(document.getElementById("include")).toHaveValue("docs/");
    await userEvent.clear(document.getElementById("library-id") as HTMLInputElement);
    await press("Dodaj bibliotekę");
    expect(document.getElementById("library-id")).toHaveAccessibleDescription(
      /Użyj postaci \/owner\/repo/,
    );
  });
});

describe("the add form's refusals", () => {
  it("goes to the ID first when the ID and the paths are both wrong", async () => {
    serve();
    renderAdd();
    await fillIn();
    await userEvent.clear(screen.getByLabelText("Library ID"));
    await userEvent.type(screen.getByLabelText("Only these paths"), "{Enter}../up");
    await press("Add library");
    expect(screen.getByLabelText("Library ID")).toHaveFocus();
    expect(screen.getByLabelText("Only these paths")).toHaveAttribute("aria-invalid", "true");
  });

  it("clears one field's error when that field changes, and no other", async () => {
    serve();
    renderAdd();
    await fillIn();
    await userEvent.clear(screen.getByLabelText("Library ID"));
    await userEvent.type(screen.getByLabelText("Only these paths"), "{Enter}../up");
    await press("Add library");
    await userEvent.type(screen.getByLabelText("Library ID"), "/");
    expect(screen.getByLabelText("Library ID")).not.toHaveAttribute("aria-invalid");
    expect(document.getElementById("include-error")).toBeInTheDocument();
  });

  it("drops the refusal of an add when a preview starts", async () => {
    serve({ add: () => refused(500, "internal") });
    renderAdd();
    await check();
    await screen.findByLabelText("Version to import");
    await press("Add library");
    await screen.findByText(/^Couldn't add the library\./);
    await press("Preview");
    await screen.findByRole("region", { name: "Files to import" });
    expect(screen.queryByText(/^Couldn't add the library\./)).not.toBeInTheDocument();
  });

  it("says nothing about an add that fails after the address changed", async () => {
    const add = held(() => refused(500, "internal"));
    serve({ add: add.answer });
    renderAdd();
    await check();
    await screen.findByLabelText("Version to import");
    await press("Add library");
    await userEvent.type(address(), "x");
    expect(screen.getByRole("button", { name: "Check repository" })).not.toHaveAttribute(
      "aria-busy",
      "true",
    );
    await add.release();
    expect(screen.queryByText(/^Couldn't add the library\./)).not.toBeInTheDocument();
    expect(address()).toHaveFocus();
  });
});

describe("the add form's late answers", () => {
  it("drops the answer of a check when the repository is marked private meanwhile", async () => {
    const slow = held(() =>
      Response.json({ host: "github", library_id: "/acme/payments", default_branch: "main" }),
    );
    serve({ check: slow.answer });
    renderAdd();
    await check();
    await userEvent.click(screen.getByLabelText("This repository is private"));
    expect(screen.getByRole("button", { name: "Check repository" })).not.toHaveAttribute(
      "aria-busy",
      "true",
    );
    await slow.release();
    expect(screen.queryByLabelText("Library ID")).not.toBeInTheDocument();
  });

  it("says an add in a toast, and one that comes late in the form only", async () => {
    const said = "Added /acme/payments";
    const late = held(() =>
      Response.json(
        {
          library_id: "/acme/payments",
          ref: "main",
          ref_kind: "branch",
          commit_sha: SHA,
          job_id: "j1",
        },
        { status: 201 },
      ),
    );
    // Once released, the same answer comes at once.
    serve({ job: () => "running", add: late.answer });
    renderAdd();
    await check();
    await screen.findByLabelText("Version to import");
    await press("Add library");
    await userEvent.type(address(), "x");
    await late.release();
    expect(await screen.findByRole("status", { name: said })).toBeInTheDocument();
    expect(toast.success).not.toHaveBeenCalled();

    await press("Check repository");
    await screen.findByLabelText("Version to import");
    await press("Add library");
    await screen.findByRole("progressbar");
    expect(toast.success).toHaveBeenCalledExactlyOnceWith(said, {
      description: "Importing main now. You can leave this page.",
    });
    expect(screen.queryByLabelText("Repository address")).not.toBeInTheDocument();
  });
});
