import { Worker as Thread } from "node:worker_threads";
import { build, type Rolldown } from "vite";
import { afterAll, beforeAll, describe, expect, it, vi } from "vitest";
import { GRAMMARS } from "./constants/highlight";
import { MAX_BLOCK } from "./constants/limits";
import { highlighted } from "./highlighter";

const fill = (head: string, unit: string) =>
  `${head}${unit.repeat((MAX_BLOCK - head.length - 1) / unit.length)}x`;
const BLANKS = {
  slash: fill("/*", " "),
  hash: fill("#", " "),
  dash: fill("--", " "),
  xml: fill("<!--", " "),
};
/** For each grammar, a long block that does not finish within the test's limit; null: none is known. */
const SLOW: Record<string, string | null> = {
  bash: null,
  console: null,
  diff: null,
  c: BLANKS.slash,
  cpp: BLANKS.slash,
  csharp: BLANKS.slash,
  css: BLANKS.slash,
  dockerfile: BLANKS.hash,
  go: BLANKS.slash,
  ini: BLANKS.hash,
  java: fill("", "$"),
  javascript: fill("", "_"),
  json: BLANKS.slash,
  markdown: null,
  php: BLANKS.slash,
  python: BLANKS.hash,
  ruby: BLANKS.hash,
  rust: BLANKS.slash,
  sql: BLANKS.dash,
  typescript: fill("", "_"),
  xml: BLANKS.xml,
  yaml: BLANKS.hash,
};

/** The worker as it is built, in a thread of Node.js: jsdom has no workers. */
beforeAll(async () => {
  const [bundle] = (await build({
    configFile: false,
    logLevel: "silent",
    build: {
      write: false,
      lib: { entry: `${import.meta.dirname}/highlight.worker.ts`, formats: ["cjs"] },
      rolldownOptions: { output: { codeSplitting: false } },
    },
  })) as Rolldown.RolldownOutput[];
  const script = `const { parentPort } = require("node:worker_threads");
    globalThis.self = { postMessage: (m) => parentPort.postMessage(m) };
    parentPort.on("message", (data) => self.onmessage({ data }));
    ${bundle?.output[0].code}`;
  vi.stubGlobal(
    "Worker",
    class {
      onmessage?: (event: { data: unknown }) => void;
      onerror?: (error: unknown) => void;
      thread = new Thread(script, { eval: true })
        .on("message", (data) => this.onmessage?.({ data }))
        .on("error", (error) => this.onerror?.(error));
      postMessage = (data: unknown) => this.thread.postMessage(data);
      terminate = () => this.thread.terminate();
    },
  );
});
afterAll(() => vi.unstubAllGlobals());

describe("highlighting in a worker", () => {
  it("has a slow block, or none, for every grammar", () => {
    expect(Object.keys(SLOW).sort()).toEqual(Object.keys(GRAMMARS).sort());
  });

  it.each(Object.entries(SLOW))("%s stops at the time limit", async (language, slow) => {
    // A busy machine only makes the block take longer, so this cannot fail there.
    if (slow) expect(await highlighted(slow, language, 50)).toBeUndefined();
    // The next block is coloured as if nothing had happened.
    expect(await highlighted("a 1 # b", language)).toContain("a");
  });

  it("gives the colours of the same grammar on the page", async () => {
    const { highlight } = await import("./highlight");
    const code = "docker run --rm a/b:1 # c";
    expect(await highlighted(code, "bash")).toBe(await highlight(code, "bash"));
    expect(await highlighted("x", "klingon")).toBeUndefined();
  });
});
