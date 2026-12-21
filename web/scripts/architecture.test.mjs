import { readFileSync } from "node:fs";
import { analyze, isSource } from "./architecture.mjs";
import policy from "./constants.json" with { type: "json" };

function rules(body, path = "src/features/search/example.tsx") {
  return analyze({ [path]: body }).diagnostics.map((d) => d.rule);
}

describe("source architecture", () => {
  it("counts LF lines, including a nonempty tail", () => {
    expect(rules("// note\u2028text\r\n".repeat(300))).toEqual([]);
    expect(rules(`${"// note\n".repeat(300)}// last`)).toContain("module-size");
  });
  it("finds fixed data through annotations and satisfies, leaving components alone", () => {
    const body = `
    export const LIMIT: number = read();
    export const byCode = {ok: [1,2], off: false} as const satisfies Table;
    const Icon = () => <div />;
    const cache = {};
    const parser = makeParser();
  `;
    expect(rules(body)).toEqual(["misplaced-constant", "misplaced-constant"]);
    expect(rules(body, "src/features/search/constants.tsx")).not.toContain("misplaced-constant");
  });
  it("catches classes, arrow helpers and nested classes", () => {
    const body = "class One {} class Two {} const f=()=>{ class Nested {} };";
    expect(rules(body)).toEqual(
      expect.arrayContaining(["extra-class", "class-helper", "nested-class"]),
    );
  });
  it("follows aliased package exports and flags a feature's private path", () => {
    const result = analyze({
      "src/features/search/index.ts": 'export {item as search} from "./_leaf";',
      "src/features/search/_leaf.ts": "export function item(){}",
      "src/app/a.ts": 'import {search as get} from "@/features/search"; get();',
      "src/app/b.ts": 'import {item} from "../features/search/_leaf";',
    });
    expect(result.modules["src/app/a.ts"].direct).toEqual(["src/features/search/index.ts"]);
    expect(result.modules["src/app/a.ts"].resolved).toEqual(["src/features/search/_leaf.ts"]);
    expect(result.diagnostics.map((v) => v.rule)).toEqual(
      expect.arrayContaining(["feature-interface", "private-module"]),
    );
  });
});

it("keeps features separate and counts distinct cross-feature imports", () => {
  const result = analyze({
    "src/features/docs/index.ts": 'import {a,b} from "@/features/search";',
    "src/features/search/index.ts": "export function a(){} export function b(){}",
  });
  expect(result.domains["features/docs"]).toEqual({ imports: ["features/search"], in: 0, out: 1 });
  expect(result.domains["features/search"].in).toBe(1);
  expect(result.diagnostics.map((v) => v.rule)).toEqual(["feature-peer"]);
});

it("distinguishes mutable state from fixed module data", () => {
  expect(rules("let busy = false; let count = 0; count++;")).toEqual([]);
});

it("follows namespace reads through a facade and catches private names", () => {
  const result = analyze({
    "src/shared/index.ts": 'export {_read} from "./data";',
    "src/shared/data.ts": "export function _read(){}",
    "src/app/use.ts": 'import * as facade from "@/shared"; facade._read()',
  });
  expect(result.modules["src/app/use.ts"].resolved).toContain("src/shared/data.ts");
  expect(
    result.diagnostics.some((v) => v.rule === "private-symbol" && v.path === "web/src/app/use.ts"),
  ).toBe(true);
});

it("measures generated files but exempts only the two named outputs from size debt", () => {
  const long = "// generated\n".repeat(301);
  for (const path of ["src/shared/lib/api-schema.d.ts", "src/routeTree.gen.ts"])
    expect(rules(long, path)).toEqual([]);
  expect(rules(long, "src/unrelated.gen.ts")).toEqual(["module-size"]);
});

it("reports static data and enum declarations with their owners", () => {
  const file = "class Widget { static LIMIT=3; value=42; } enum Mode { On }";
  expect(analyze({ "src/shared/widget.ts": file }).diagnostics.map((d) => d.symbol)).toEqual([
    "Widget.LIMIT",
    "Mode",
  ]);
});

it.each(["architecture", "architecture-shape"])("%s passes its own checks", (name) => {
  const script = readFileSync(`scripts/${name}.mjs`, "utf8");
  expect(rules(script, `scripts/${name}.ts`)).toEqual([]);
});

it("keeps private modules local to a feature or the shared area", () => {
  const result = analyze({
    "src/features/a/model/_y.ts": "export function read() {}",
    "src/features/a/components/x.ts": 'import { read } from "../model/_y";',
    "src/shared/data/_z.ts": "export function read() {}",
    "src/shared/lib/use.ts": 'import { read } from "../data/_z";',
    "src/features/b/use.ts": 'import { read } from "@/features/a/model/_y";',
  });
  expect(result.diagnostics.filter((d) => d.rule === "private-module").map((d) => d.path)).toEqual([
    "web/src/features/b/use.ts",
  ]);
});

it("allows fixed data in shared config only under the documented path", () => {
  expect(rules("export const LIMIT = 7;", "src/shared/config/env.ts")).toEqual([]);
  expect(rules("export const LIMIT = 7;", "src/features/x/config/env.ts")).toEqual([
    "misplaced-constant",
  ]);
});

it("checks authored helpers in test directories and excludes only test files and setup", () => {
  const paths = [
    "src/features/search/tests/helper.ts",
    "src/test/helper.tsx",
    "src/__tests__/helper.ts",
    "src/test/setup.ts",
    "src/view.test.tsx",
    "src/view.spec.ts",
  ];
  const files = Object.fromEntries(
    paths.filter(isSource).map((path) => [path, "// line\n".repeat(400)]),
  );
  const large = analyze(files).diagnostics.filter((d) => d.rule === "module-size");
  expect(large.map((d) => d.path).sort()).toEqual(
    paths
      .slice(0, 3)
      .map((path) => `web/${path}`)
      .sort(),
  );
});

it("reports a directory over the width limit once, counting only its own source files", () => {
  const limit = policy.limits.MAX_MODULES;
  const folder = (count, dir = "src/shared/wide") =>
    Object.fromEntries(
      Array.from({ length: count }, (_, i) => [`${dir}/m${i}.ts`, `export const m${i} = 1;\n`]),
    );
  const widths = (files) =>
    analyze(files)
      .diagnostics.filter((d) => d.rule === "package-width")
      .map(({ path, line, symbol, value }) => ({ path, line, symbol, value }));

  expect(limit).toBe(9);
  // At the limit, beside a subdirectory, a test, a spec and a generated file, none of which count.
  const atLimit = {
    ...folder(limit, "src/routes"),
    ...folder(limit, "src/routes/nested"),
    "src/routes/view.test.tsx": "",
    "src/routes/view.spec.ts": "",
    "src/routeTree.gen.ts": "",
  };
  expect(widths(atLimit)).toEqual([]);
  expect(widths({ ...folder(limit + 1), ...folder(limit, "src/shared/wide/inner") })).toEqual([
    { path: "web/src/shared/wide", line: 1, symbol: "modules", value: limit + 1 },
  ]);
  // Only the web client's sources: a script directory is not measured.
  expect(widths(folder(limit + 1, "scripts"))).toEqual([]);
});
