// What the recorder reads from a page or a terminal. Every text is checked before it is kept.
import { mkdirSync, writeFileSync } from "node:fs";
import { hostname, userInfo } from "node:os";
import type { Locator, Page } from "@playwright/test";
import type { Box, Line } from "../videos/src/recording";
import { leaks } from "./frame-check";
import { env } from "./stable";

const TERMINALS = "../videos/public/terminals";
const SECRETS = [userInfo().username, hostname(), hostname().split(".")[0], env("SHOTS_PASSWORD")];

/** An error if `text` has something that must not be in a video. */
export function checkText(text: string) {
  const found = leaks(text, SECRETS);
  if (found.length) throw new Error(`the frame would show ${found.join(" and ")}`);
}

/** The text of a page that is in `box`: the rest of a GitHub page has links to other sites. */
export const textIn = (page: Page, box: Box) =>
  page.evaluate(({ x, y, width, height }) => {
    const seen: string[] = [];
    const inside = (rect: DOMRect) =>
      rect.width && rect.right > x && rect.left < x + width && rect.bottom > y && rect.top < y + height;
    const texts = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    while (texts.nextNode()) {
      const range = document.createRange();
      range.selectNodeContents(texts.currentNode);
      if ([...range.getClientRects()].some(inside)) seen.push(texts.currentNode.textContent ?? "");
    }
    for (const field of document.querySelectorAll("input")) {
      if (field.type !== "password" && inside(field.getBoundingClientRect())) seen.push(field.value);
    }
    return seen.join("\n");
  }, box);

export async function boxOf(locator: Locator): Promise<Box> {
  const box = await locator.boundingBox();
  if (!box) throw new Error(`${locator} is not on the page`);
  return box;
}

/** Saves the lines of a terminal or a file, for the videos to draw as text. */
export function saveLines(name: string, lines: Line[]) {
  const last = lines.findLastIndex(({ text }) => text.trim());
  const kept = lines.slice(0, last + 1);
  checkText(kept.map(({ text }) => text).join("\n"));
  mkdirSync(TERMINALS, { recursive: true });
  writeFileSync(`${TERMINALS}/${name}.json`, JSON.stringify(kept, null, 1));
}

/** Pictures of the whole window with the places of some parts of it, for a film that takes the parts
 * out of the page. */
export class Lifts {
  private readonly taken: Record<string, Record<string, Box>> = {};
  private readonly folder: string;

  constructor(
    private readonly page: Page,
    private readonly name: string,
  ) {
    this.folder = `../videos/public/films/${name}`;
    mkdirSync(this.folder, { recursive: true });
  }

  async take(name: string, parts: Record<string, Locator>) {
    const size = this.page.viewportSize() ?? { width: 0, height: 0 };
    checkText(await textIn(this.page, { x: 0, y: 0, ...size }));
    await this.page.evaluate(() => document.fonts.ready);
    await this.page.screenshot({ path: `${this.folder}/${name}.png`, animations: "disabled" });
    const boxes = Object.entries(parts).map(async ([part, locator]) => [part, await boxOf(locator)] as const);
    this.taken[name] = Object.fromEntries(await Promise.all(boxes));
  }

  save = () => writeFileSync(`${this.folder}.json`, JSON.stringify(this.taken, null, 1));
}
