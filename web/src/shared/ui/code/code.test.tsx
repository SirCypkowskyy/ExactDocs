import { render, waitFor } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { Code } from "./code";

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
});
