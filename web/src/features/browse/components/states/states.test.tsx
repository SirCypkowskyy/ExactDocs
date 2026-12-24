import { act, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { BusyIcon } from "./busy-icon";
import { LoadingRow } from "./loading-row";

const icon = <svg data-testid="own-icon" />;
const wait = (ms: number) => act(() => vi.advanceTimersByTime(ms));

describe("spinners of the library page", () => {
  beforeEach(() => vi.useFakeTimers());
  afterEach(() => vi.useRealTimers());

  it("keeps the icon through a fast answer and holds a spinner that has shown", () => {
    const { rerender, container } = render(<BusyIcon busy>{icon}</BusyIcon>);
    const spinner = () => container.querySelector(".spin");
    wait(499);
    expect(spinner()).toBeNull();
    expect(screen.getByTestId("own-icon")).toBeInTheDocument();
    wait(1);
    expect(spinner()).not.toBeNull();
    rerender(<BusyIcon busy={false}>{icon}</BusyIcon>);
    wait(199);
    expect(spinner()).not.toBeNull();
    wait(1);
    expect(spinner()).toBeNull();
    expect(screen.getByTestId("own-icon")).toBeInTheDocument();
  });

  it("reserves a folder's loading row and shows it only when the folder is slow", () => {
    render(<LoadingRow level={2} style={{}} label="Loading" />);
    const row = screen.getByRole("treeitem", { name: "Loading" });
    expect(row).toHaveClass("opacity-0");
    wait(500);
    expect(row).not.toHaveClass("opacity-0");
  });
});
