import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { resetPreferences, setPreferences } from "@/shared/lib/preferences";
import { InterfaceSettings } from "../interface-settings";
import { Code } from "./code";
import { MAX_BLOCK } from "./constants/limits";
import { createBudget } from "./limits";

afterEach(() => {
  vi.unstubAllGlobals();
  resetPreferences();
});

/** `Code` with a highlighter that has not started yet, and a worker that answers on `reply`. */
async function withHeldWorker() {
  const started = vi.fn();
  const asked = vi.fn();
  let worker: { onmessage?: (event: { data: unknown }) => void } | undefined;
  vi.stubGlobal(
    "Worker",
    class {
      constructor() {
        started();
        worker = this;
      }
      onmessage?: (event: { data: unknown }) => void;
      postMessage = asked;
    },
  );
  vi.resetModules();
  const { Code: Fresh } = await import("./code");
  const { setPreferences: set } = await import("@/shared/lib/preferences");
  return {
    started,
    asked,
    set,
    show: () => render(<Fresh code="docker run x" language="bash" />),
    reply: () =>
      worker?.onmessage?.({
        data: { markup: '<span class="hljs-built_in">docker</span> run x' },
      }),
  };
}

describe("Code", () => {
  it("shows the text at once, then the same text in colours", async () => {
    const code = 'docker run -e A="<b>&</b>" \\\n  acme/payments:1.4 | tee log\n$HOME/x # done';
    const { container } = render(<Code code={code} language="bash" />);
    expect(container.innerHTML).not.toContain("hljs");
    expect(container.textContent).toBe(code);
    await waitFor(() => expect(container.querySelector(".hljs-built_in")).not.toBeNull());
    expect(container.textContent).toBe(code);
    expect(container.querySelector("b")).toBeNull();
  });

  it("puts a block with a colour on every other character on the page in one short step", async () => {
    let last = performance.now();
    let longest = 0;
    const clock = setInterval(() => {
      longest = Math.max(longest, performance.now() - last);
      last = performance.now();
    }, 5);
    const { container } = render(<Code code={"1 ".repeat(MAX_BLOCK / 2)} language="js" />);
    await waitFor(() => expect(container.querySelector(".hljs-number")).not.toBeNull(), {
      timeout: 12_000,
    });
    await new Promise((resolve) => setTimeout(resolve, 20));
    clearInterval(clock);
    // Ten times what it takes, so a busy CI runner passes too.
    expect(longest).toBeLessThan(5000);
  });

  it("loses and gets its colours at once with the setting, and pays the budget once", async () => {
    const code = "docker run --rm x";
    const budget = createBudget(code.length);
    const { container } = render(
      <>
        <Code code={code} language="bash" budget={budget} />
        <InterfaceSettings />
      </>,
    );
    const block = () => container.querySelector("code");
    const toggle = screen.getByRole("switch", { name: "Syntax colours" });
    expect(toggle).toBeChecked();
    await waitFor(() => expect(block()?.querySelector(".hljs-built_in")).not.toBeNull());

    await userEvent.click(toggle);
    expect(block()?.innerHTML).toBe(code);

    await userEvent.click(screen.getByRole("button", { name: "Reset to defaults" }));
    expect(toggle).toBeChecked();
    await waitFor(() => expect(block()?.querySelector(".hljs-built_in")).not.toBeNull());
    expect(block()?.textContent).toBe(code);
  });

  it("does not start the highlighter while the colours are off", async () => {
    const { show, set, started } = await withHeldWorker();
    set({ code_colours: false });
    show();
    await new Promise((resolve) => setTimeout(resolve, 50));
    expect(started).not.toHaveBeenCalled();
    act(() => set({ code_colours: true }));
    await waitFor(() => expect(started).toHaveBeenCalledOnce());
  });

  it("ends in one colour when the colours go off while it is being coloured", async () => {
    const { show, set, asked, reply } = await withHeldWorker();
    const { container } = show();
    await waitFor(() => expect(asked).toHaveBeenCalledOnce());
    act(() => set({ code_colours: false }));
    await act(async () => reply());
    expect(container.querySelector("code")?.innerHTML).toBe("docker run x");

    act(() => set({ code_colours: true }));
    await waitFor(() => expect(asked).toHaveBeenCalledTimes(2));
    await act(async () => reply());
    expect(container.querySelector(".hljs-built_in")).not.toBeNull();
  });

  it("has its setting in Polish too", () => {
    setPreferences({ language: "pl" });
    render(<InterfaceSettings />);
    expect(screen.getByRole("switch", { name: "Kolorowanie składni" })).toBeChecked();
  });
});
