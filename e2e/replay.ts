// Feeds the bytes a program wrote to xterm.js again, at the times it wrote them, and keeps every
// picture they make. Nothing is added, moved or coloured here.
import type { Page } from "@playwright/test";
import { type Picture, type Run, type Screens, textOf } from "../videos/src/screens";
import type { record } from "./agents";
import { leaks } from "./frame-check";
import { draw, write } from "./terminal";

/** Bytes that come this soon after each other are one picture: a program writes it in pieces. */
const TOGETHER = 8;

export async function replay(
  page: Page,
  { columns, rows, bytes }: Awaited<ReturnType<typeof record>>,
): Promise<Screens> {
  await draw(page, columns, rows);
  const pictures: Picture[] = [];
  const last: Record<number, string> = {};
  let first = 0;
  for (const [i, [at, base64]] of bytes.entries()) {
    await write(page, base64);
    if (bytes[i + 1]?.[0] - at < TOGETHER) continue;
    const now = await page.evaluate(look, first);
    if (!now) continue; // the program has said that its picture isn't finished
    // A line keeps its number when it leaves the screen, so a window can go back to it. What left it
    // since the last picture was written in between.
    const changed = now.screen
      .map((runs, y) => [first + y, runs] as const)
      .filter(([line, runs]) => JSON.stringify(runs) !== last[line]);
    for (const [line, runs] of changed) last[line] = JSON.stringify(runs);
    const cursor = now.cursor as Picture["cursor"];
    first = now.first;
    pictures.push({ at, rows: Object.fromEntries(changed), ...(cursor && { cursor }) });
  }
  return withoutPlan({ columns, rows, pictures });
}

/** The start screen of Claude Code has the account's plan after the model. These cells are empty in the
 * copy the film reads. It is the only change to a recording. */
function withoutPlan(screens: Screens): Screens {
  const PLAN = /(?<=· )Claude (Max|Pro|Ultra|Team|Enterprise)\b( \d+x)?/;
  const places = new Set<string>();
  for (const { rows } of screens.pictures) {
    for (const [line, runs] of Object.entries(rows)) {
      const plan = PLAN.exec(textOf(runs));
      if (!plan) continue;
      places.add(line);
      rows[Number(line)] = covered(runs, plan.index, plan.index + plan[0].length);
    }
  }
  if (places.size > 1) throw new Error("the plan is on screen in a second place");
  const text = screens.pictures.map(({ rows }) => Object.values(rows).map(textOf).join("\n"));
  const found = leaks(text.join("\n"), []);
  if (found.length) throw new Error(`the pictures have ${found.join()}`);
  return screens;
}

/** A row with nothing in its cells `from` up to `to`, where every letter takes one cell. */
function covered(runs: Run[], from: number, to: number): Run[] {
  let at = 0;
  return runs.map((run) => {
    const text = [...run.text].map((letter, i) => (at + i >= from && at + i < to ? " " : letter));
    at += run.cells;
    return { ...run, text: text.join("") };
  });
}

/** In the page: the lines from `since` to the end of the screen, as runs of cells that look the same. */
function look(since: number) {
  const { terminal } = window as any;
  if (terminal.modes.synchronizedOutputMode) return null;
  // The colours xterm.js has for the numbers 0 to 255.
  const { ansi } = terminal._core._themeService.colors;
  const color = (cell: any, side: "Fg" | "Bg") => {
    const number = cell[`get${side}Color`]();
    if (cell[`is${side}RGB`]()) return `#${number.toString(16).padStart(6, "0")}`;
    if (!cell[`is${side}Palette`]()) return undefined;
    const bright = side === "Fg" && cell.isBold() && number < 8 ? 8 : 0;
    return ansi[number + bright].css as string;
  };
  const { theme } = terminal.options;
  const buffer = terminal.buffer.active;
  const first = buffer.baseY;
  const screen = Array.from({ length: first + terminal.rows - since }, (_, y) => {
    const line = buffer.getLine(since + y);
    const runs: any[] = [];
    let last = "";
    for (let x = 0; x < terminal.cols; x++) {
      const cell = line.getCell(x);
      const cells = cell.getWidth();
      if (!cells) continue;
      let [fg, bg] = [color(cell, "Fg"), color(cell, "Bg")];
      if (cell.isInverse()) [fg, bg] = [bg ?? theme.background, fg ?? theme.foreground];
      const style = {
        ...(fg && { color: fg }),
        ...(bg && { back: bg }),
        ...(cell.isBold() && { bold: true }),
        ...(cell.isDim() && { dim: true }),
        ...(cell.isItalic() && { italic: true }),
        ...(cell.isUnderline() && { underline: true }),
      };
      const text = cell.isInvisible() ? " " : cell.getChars() || " ";
      const key = JSON.stringify(style) + (cells === 2 || text.length > 1 ? x : "");
      if (key === last) {
        runs.at(-1).text += text;
        runs.at(-1).cells += cells;
      } else runs.push({ text, cells, ...style });
      last = key;
    }
    while (runs.length && !runs.at(-1).back && !runs.at(-1).underline && !runs.at(-1).text.trim())
      runs.pop();
    return runs;
  });
  const hidden = terminal._core.coreService.isCursorHidden;
  return { first, screen, cursor: hidden ? undefined : [buffer.cursorX, first + buffer.cursorY] };
}
