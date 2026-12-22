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
    private readonly page: Page,
    private readonly video: string,
  ) {
    rmSync(`${PUBLIC}/components/${video}`, { recursive: true, force: true });
    mkdirSync(`${PUBLIC}/components/${video}`, { recursive: true });
  }

  /** Saves `component` as it is now, whole, with the places of its `parts`. `around` is a margin for
   * what it draws outside its box, like the ring of a field in focus. */
  async save(name: string, component: Locator, parts: Record<string, Locator> = {}, around = 0) {
    await this.page.waitForLoadState("networkidle");
    await settled(this.page);
    await component.scrollIntoViewIfNeeded();
    const inner = await boxOf(component);
    const box = {
      x: inner.x - around,
      y: inner.y - around,
      width: inner.width + 2 * around,
      height: inner.height + 2 * around,
    };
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

async function boxOf(locator: Locator): Promise<Box> {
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

