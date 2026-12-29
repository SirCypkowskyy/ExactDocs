import { describe, expect, it } from "vitest";
// A copy of packages/exactdocs/tests/fixtures/heading_anchors.json (the Docker build sees only web/);
// test_chunker.py checks the two are identical and tests the Python chunker against the same table.
import vectors from "./fixtures/heading_anchors.json";
import { headingAnchors } from "./parse";

describe("heading anchors match the chunk anchors", () => {
  it.each(vectors.cases)("$name", ({ markdown, anchors }) => {
    const top = headingAnchors(markdown)
      .filter((h) => h.topLevel)
      .map((h) => h.anchor);
    expect(top).toEqual(anchors);
  });
});

// CodeQL's worst cases for the old attribute-list pattern (exponential): they stay heading text.
describe("a near attribute list", () => {
  it.each([
    `{{-=${"!-=".repeat(5000)}`,
    `{{.${"---=!.".repeat(5000)}`,
    `{{#${"-.-#".repeat(5000)}`,
  ])(
    "fails fast",
    (tail) => {
      const [heading] = headingAnchors(`## T ${tail}\n`);
      expect(heading?.text).toBe(`T ${tail}`);
    },
    5000,
  );
});

it.each([
  ["Two  words  \t {#here}", "Two  words", "here"],
  ["Two  words{#here}", "Two  words", "here"],
  ["Two  words  {here}", "Two  words  {here}", "two--words--here"],
])("takes the blanks before an attribute list with it: %j", (heading, text, anchor) => {
  expect(headingAnchors(`## ${heading}\n`)).toMatchObject([{ text, anchor }]);
});

it("keeps suffixes across explicit IDs and repeated headings", () => {
  const headings = headingAnchors("# A\n# A\n# A-1\n# A\n# B {#a}\n" + "# A\n".repeat(20_000));
  expect(headings.slice(0, 5).map((h) => h.anchor)).toEqual(["a", "a-1", "a-1-1", "a-2", "a"]);
  expect(headings.at(-1)?.anchor).toBe("a-20002");
}, 30_000);
