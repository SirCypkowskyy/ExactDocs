import { act, fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Save } from "lucide-react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { NetworkError } from "@/shared/lib/async/network-error";
import { getJson, HttpError } from "@/shared/lib/http";
import { resetPreferences, setPreferences } from "@/shared/lib/preferences";
import { Button } from "../button";
import { DialogContent, DialogRoot, DialogTitle, useDialogBusy } from "../dialog";
import { Field } from "../field";
import { Toaster } from "../sonner";
import { TagChips } from "../tag-chips";
import { copyText } from "./copy-text";
import { failureReason } from "./failure";
import { KeepWhileClosing } from "./keep-while-closing";
import { RetryButton } from "./retry-button";
import { standingErrors } from "./standing-errors";

describe("a pending button", () => {
  beforeEach(() => void vi.useFakeTimers());
  afterEach(() => void vi.useRealTimers());

  it("is busy at once, and covers its unchanged label with a spinner only after 500 ms", () => {
    const { container } = render(
      <Button pending>
        <Save aria-hidden="true" />
        Save
      </Button>,
    );
    const button = screen.getByRole("button", { name: "Save" });
    expect(button).toHaveAttribute("aria-busy", "true");
    act(() => vi.advanceTimersByTime(499));
    expect(container.querySelector(".spin")).toBeNull();
    act(() => vi.advanceTimersByTime(1));
    // Out of the flow, over a label that still takes its place: the width cannot change.
    expect(container.querySelector(".spin")).toHaveClass("absolute");
    expect(button.querySelector("svg")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Save" })).toBe(button);
  });
});

describe("RetryButton", () => {
  it("asks once while the request runs, then can be pressed again", async () => {
    let answer: () => void = () => {};
    const onRetry = vi.fn(() => new Promise<void>((resolve) => (answer = resolve)));
    render(<RetryButton onRetry={onRetry} />);
    const button = screen.getByRole("button", { name: "Try again" });
    await userEvent.dblClick(button);
    expect(onRetry).toHaveBeenCalledTimes(1);
    expect(button).toHaveAttribute("aria-busy", "true");
    await act(async () => answer());
    expect(button).not.toHaveAttribute("aria-busy");
    await userEvent.click(button);
    expect(onRetry).toHaveBeenCalledTimes(2);
  });
});

describe("failureReason", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("tells no answer, a refusal, a server error and a bug in the page apart", () => {
    const refused = new HttpError(409, "/v1/x", { error: "taken", detail: "It is taken." });
    expect(failureReason(new NetworkError(new TypeError("x")), "en")).toMatch(/didn't answer/);
    expect(failureReason(refused, "en")).toBe("It is taken.");
    expect(failureReason(new HttpError(503, "/v1/x"), "en")).toMatch(/error 503.*server's side/);
    expect(failureReason(new TypeError("undefined is not a function"), "pl")).toMatch(
      /błąd w ExactDocs/,
    );
  });

  it("knows a request that got no answer from the browser's own error", async () => {
    vi.stubGlobal("fetch", () => Promise.reject(new TypeError("Failed to fetch")));
    await expect(getJson("/v1/session")).rejects.toBeInstanceOf(NetworkError);
  });
});

describe("standingErrors", () => {
  const typed = (name: string) => ({ target: { name } }) as never;

  it("keeps what the checks still find, drops what is right now, and adds nothing", () => {
    const shown = { username: "Choose a name.", password: "Too short." };
    const found = { password: "Too short.", confirm: "No match." };
    expect(standingErrors(shown, found, typed("new-username"))).toEqual({ password: "Too short." });
    expect(standingErrors(shown, shown, typed("new-username"))).toBe(shown);
  });

  it("keeps a server's refusal until its own field changes", () => {
    const shown = { username: "That name is taken." };
    expect(standingErrors(shown, {}, typed("new-password"))).toBe(shown);
    expect(standingErrors(shown, {}, typed("new-username"))).toEqual({});
  });

  it("clears a repeated password's error from the password too", () => {
    expect(standingErrors({ confirm: "No match." }, {}, typed("new-password"))).toEqual({});
  });
});

describe("KeepWhileClosing", () => {
  it("keeps the last words while the dialog closes", () => {
    const words = (open: boolean, name: string) => (
      <KeepWhileClosing open={open}>Remove {name}?</KeepWhileClosing>
    );
    const { container, rerender } = render(words(true, "ada"));
    rerender(words(false, ""));
    expect(container).toHaveTextContent("Remove ada?");
    rerender(words(true, "bob"));
    expect(container).toHaveTextContent("Remove bob?");
  });
});

describe("copyText", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    Reflect.deleteProperty(document, "execCommand");
  });

  it("uses the copy command where the clipboard API is missing (plain HTTP)", async () => {
    vi.stubGlobal("navigator", { ...navigator, clipboard: undefined });
    const setData = vi.fn();
    document.execCommand = () =>
      document.dispatchEvent(
        Object.assign(new Event("copy", { cancelable: true }), { clipboardData: { setData } }),
      );
    expect(await copyText("abc")).toBe(true);
    expect(setData).toHaveBeenCalledWith("text/plain", "abc");
  });

  it("says so when nothing can copy", async () => {
    vi.stubGlobal("navigator", { ...navigator, clipboard: undefined });
    render(<Toaster />);
    await act(async () => expect(await copyText("abc", "Copied.")).toBe(false));
    expect(await screen.findByText(/Couldn't copy/)).toBeInTheDocument();
    expect(screen.queryByText("Copied.")).toBeNull();
  });
});

function Saving({ busy }: { busy: boolean }) {
  useDialogBusy(busy);
  return <DialogTitle>New user</DialogTitle>;
}

describe("a dialog with a form", () => {
  it("cannot be closed while the form is being saved", () => {
    const onOpenChange = vi.fn();
    const dialog = (busy: boolean) => (
      <DialogRoot open onOpenChange={onOpenChange}>
        <DialogContent aria-describedby={undefined}>
          <Saving busy={busy} />
        </DialogContent>
      </DialogRoot>
    );
    const { rerender } = render(dialog(true));
    fireEvent.keyDown(screen.getByRole("dialog"), { key: "Escape" });
    expect(onOpenChange).not.toHaveBeenCalled();
    rerender(dialog(false));
    fireEvent.keyDown(screen.getByRole("dialog"), { key: "Escape" });
    expect(onOpenChange).toHaveBeenCalledWith(false);
  });
});

describe("states that never rely on colour or silence", () => {
  afterEach(() => resetPreferences());

  it("puts an icon beside a field's error and keeps the text as its description", () => {
    render(<Field id="name" label="Name" error="Enter a name." />);
    const input = screen.getByRole("textbox", { name: "Name" });
    expect(input).toHaveAccessibleDescription("Enter a name.");
    expect(document.getElementById("name-error")?.closest("p")?.querySelector("svg")).toBeVisible();
  });

  it("says that tags failed to load instead of hiding the filter", async () => {
    setPreferences({ language: "pl" });
    const onRetry = vi.fn();
    render(
      <TagChips
        facets={[]}
        value={undefined}
        loading={false}
        failed
        onRetry={onRetry}
        truncated={false}
        onChange={() => {}}
      />,
    );
    expect(screen.getByRole("alert")).toHaveTextContent("Nie udało się wczytać tagów.");
    await userEvent.click(screen.getByRole("button", { name: "Spróbuj ponownie" }));
    expect(onRetry).toHaveBeenCalled();
  });
});
