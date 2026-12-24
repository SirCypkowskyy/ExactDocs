import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { getJson } from "@/shared/lib/http";
import { resetPreferences, setPreferences } from "@/shared/lib/preferences";
import { ConfirmDialog } from "../confirm-dialog";
import { TableError } from "../data-table/states";
import { FormAlert } from "../form-alert";
import { TooltipProvider } from "../tooltip";
import { FieldError } from "./field-error";
import { LoadFailed, OutOfDate } from "./load-failed";

const ID = "9f2c4e6a8b0d1f35";

/** What the client throws for this answer; `undefined` is no answer at all. */
async function failure(status: number | undefined, body: unknown = { request_id: ID }) {
  vi.stubGlobal("fetch", async () => {
    if (status === undefined) throw new TypeError("Failed to fetch");
    return typeof body === "string"
      ? new Response(body, { status })
      : Response.json({ error: "x", detail: "It failed.", ...(body as object) }, { status });
  });
  return getJson("/v1/session").catch((error: unknown) => error);
}

const retry = () => {};
const PARTS: Record<string, (error: unknown) => ReactNode> = {
  "a block of a page": (error) => (
    <LoadFailed query={{ error, refetch: retry }}>It failed.</LoadFailed>
  ),
  "data that stayed": (error) => (
    <OutOfDate query={{ isRefetchError: true, error, refetch: retry }} />
  ),
  "a table": (error) => <TableError query={{ error, refetch: retry }} />,
  "a form": (error) => <FormAlert id="alert" message="It failed." cause={error} />,
  "a field": (error) => (
    <FieldError id="field" cause={error}>
      It failed.
    </FieldError>
  ),
  "a confirmation": (error) => (
    <ConfirmDialog
      open
      onOpenChange={retry}
      title="Remove it?"
      confirmLabel="Remove"
      error="It failed."
      cause={error}
      onConfirm={retry}
    />
  ),
};
const show = (part: ReactNode) => render(<TooltipProvider>{part}</TooltipProvider>);

describe("the request ID of a server error", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    resetPreferences();
  });

  it.each(Object.entries(PARTS))("is shown and copied on %s", async (_, part) => {
    const error = await failure(500);
    const user = userEvent.setup();
    show(part(error));
    expect(screen.getByText(ID)).toBeVisible();
    await user.click(screen.getByRole("button", { name: "Copy request ID" }));
    expect(await navigator.clipboard.readText()).toBe(ID);
  });

  it.each(Object.entries(PARTS))("is left out on %s for any other failure", async (_, part) => {
    const others = [
      await failure(404),
      await failure(undefined),
      await failure(502, "<html>Bad gateway</html>"),
      new TypeError("a bug in the page"),
    ];
    for (const error of others) {
      const { unmount } = show(part(error));
      expect(screen.queryByText(/Request ID/)).toBeNull();
      expect(screen.queryByRole("button", { name: /Copy/ })).toBeNull();
      unmount();
    }
  });

  it("is named in Polish", async () => {
    setPreferences({ language: "pl" });
    show(PARTS["a form"]?.(await failure(503)));
    expect(screen.getByRole("alert")).toHaveTextContent(`ID żądania: ${ID}`);
    expect(screen.getByRole("button", { name: "Kopiuj: ID żądania" })).toBeVisible();
  });
});
