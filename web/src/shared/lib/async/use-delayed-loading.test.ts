import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { useDelayedLoading } from "./use-delayed-loading";

beforeEach(() => void vi.useFakeTimers());
afterEach(() => void vi.useRealTimers());

const start = () =>
  renderHook(({ loading }) => useDelayedLoading(loading), { initialProps: { loading: true } });
const wait = (ms: number) => act(() => vi.advanceTimersByTime(ms));

it("never shows for an answer that comes within 500 ms", () => {
  const { result, rerender } = start();
  wait(499);
  expect(result.current).toBe(false);
  rerender({ loading: false });
  wait(1000);
  expect(result.current).toBe(false);
});

it("stays for 200 ms once it shows, even if the answer comes at once", () => {
  const { result, rerender } = start();
  wait(500);
  expect(result.current).toBe(true);
  rerender({ loading: false });
  wait(199);
  expect(result.current).toBe(true);
  wait(1);
  expect(result.current).toBe(false);
});

it("goes with the answer when it has been up long enough", () => {
  const { result, rerender } = start();
  wait(2000);
  rerender({ loading: false });
  wait(0);
  expect(result.current).toBe(false);
});
