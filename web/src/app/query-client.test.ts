import { onlineManager } from "@tanstack/react-query";
import { afterEach, expect, it } from "vitest";
import { createQueryClient } from "./query-client";

afterEach(() => onlineManager.setOnline(true));

it("asks a server on this network even when the browser reports no internet", async () => {
  onlineManager.setOnline(false);
  const answer = createQueryClient().fetchQuery({ queryKey: ["x"], queryFn: async () => "ok" });
  await expect(answer).resolves.toBe("ok");
});
