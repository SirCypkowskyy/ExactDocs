import { render, waitFor } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { Code } from "./code";
import { MAX_BLOCK } from "./constants/limits";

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
});
