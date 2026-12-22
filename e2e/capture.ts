// Takes from the running product what the videos are composed of: single components as pictures at
// three times their size, and the text of a terminal. Every text is checked like a frame's.
import { mkdirSync, rmSync, writeFileSync } from "node:fs";
import type { Locator, Page } from "@playwright/test";
import type { Box, Component, Line } from "../videos/src/recording";
import { settled } from "./helpers";
import { check, checkText } from "./take";
import type { Screen } from "./terminal";

const PUBLIC = "../videos/public";

/** The components of one video. Give the page `deviceScaleFactor: 3` and the dark theme. */
export class Components {
  private readonly all: Record<string, Component> = {};

  constructor(
    private page: Page,
    private readonly video: string,
  ) {
    rmSync(`${PUBLIC}/components/${video}`, { recursive: true, force: true });
    mkdirSync(`${PUBLIC}/components/${video}`, { recursive: true });
  }

  /** The same set, from another page. */
  on(page: Page): this {
    this.page = page;
    return this;
  }

  /** Saves `component` as it is now, whole, with the places of its `parts`; if it is a list, all that
   * is between the first and the last of them. `around` is a margin for what it draws outside its
   * box, like the ring of a field in focus. */
  async save(
    name: string,
    component: Locator | Locator[],
    parts: Record<string, Locator> = {},
    around = 0,
  ) {
    await this.page.waitForLoadState("networkidle");
    await settled(this.page);
    const all = [component].flat();
    await all[0].scrollIntoViewIfNeeded();
    const boxes = await Promise.all(all.map(boxOf));
    const x = Math.min(...boxes.map((one) => one.x)) - around;
    const y = Math.min(...boxes.map((one) => one.y)) - around;
    const width = Math.max(...boxes.map((one) => one.x + one.width)) + around - x;
    const height = Math.max(...boxes.map((one) => one.y + one.height)) + around - y;
    const box = { x, y, width, height };
    const places = Object.entries(parts).map(
      async ([part, locator]) => [part, await boxOf(locator)] as const,
    );
    await this.area(name, box, Object.fromEntries(await Promise.all(places)), () =>
      check(this.page),
    );
  }

  /** Saves what is in `box`, a part of the page. `checked` throws if its text must not be seen; it
   * runs before and after the picture. */
  async area(name: string, box: Box, parts: Record<string, Box>, checked: () => Promise<void>) {
    const file = `components/${this.video}/${name}.png`;
    await checked();
    const picture = await this.page.screenshot({ caret: "initial", clip: box });
    await checked();
    writeFileSync(`${PUBLIC}/${file}`, picture);
    const places = Object.entries(parts).map(([part, { x, y, width, height }]) => [
      part,
      { x: x - box.x, y: y - box.y, width, height },
    ]);
    const { width, height } = box;
    this.all[name] = { file, width, height, parts: Object.fromEntries(places) };
    const list = `${PUBLIC}/components/${this.video}.json`;
    writeFileSync(list, JSON.stringify(this.all, null, 1));
  }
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

/** Saves the lines of a terminal below its `header`: xterm's cells, not a picture of them. */
export async function saveTerminal(name: string, screen: Screen, header = 0) {
  const lines: Line[] = (await screen.lines()).slice(header);
  while (!lines.at(-1)?.text.trim()) lines.pop();
  checkText(lines.map((line) => line.text).join("\n"));
  mkdirSync(`${PUBLIC}/terminals`, { recursive: true });
  writeFileSync(`${PUBLIC}/terminals/${name}.json`, JSON.stringify(lines, null, 1));
}

