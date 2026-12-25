// Feeds the bytes a program wrote to xterm.js again, at the times it wrote them, and keeps every
// picture they make. Nothing is added, moved or coloured here.
import type { Page } from "@playwright/test";
import { type Out, type Picture, type Run, type Screens, textOf } from "../videos/src/screens";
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
  let last: string[] = [];
  for (const [i, [at, base64]] of bytes.entries()) {
    await write(page, base64);
    if (bytes[i + 1]?.[0] - at < TOGETHER) continue;
    const now = await page.evaluate(look);
    if (!now) continue; // the program has said that its picture isn't finished
    const kept = now.screen.map((runs) => JSON.stringify(runs));
    const changed = now.screen.map((runs, y) => [y, runs] as const);
    const cursor = now.cursor as Picture["cursor"];
    pictures.push({
      at,
      rows: Object.fromEntries(changed.filter(([y]) => kept[y] !== last[y])),
      ...(cursor && { cursor }),
    });
    last = kept;
  }
  return withoutPlan({ columns, rows, pictures });
}

/** The start screen of Claude Code has the account's plan after the model. The film's frame ends
 * before it, and the copy the film reads doesn't have it at all. */
function withoutPlan(screens: Screens): Screens {
  const PLAN = /(?<=· )Claude (Max|Pro|Ultra|Team|Enterprise)\b.*/;
  let out: Out | undefined;
  for (const { at, rows } of screens.pictures) {
    for (const [row, runs] of Object.entries(rows)) {
      const plan = PLAN.exec(textOf(runs));
      if (plan) {
        if (out && (out.row !== Number(row) || out.until < at))
          throw new Error("the plan is on screen in a second place");
        out = { row: Number(row), column: plan.index, until: Number.POSITIVE_INFINITY };
        rows[Number(row)] = before(runs, plan.index);
      } else if (out?.row === Number(row) && out.until > at) out.until = at;
    }
  }
  const text = screens.pictures.map(({ rows }) => Object.values(rows).map(textOf).join("\n"));
  const found = leaks(text.join("\n"), []);
  if (found.length) throw new Error(`the pictures have ${found.join()}`);
  return { ...screens, ...(out && { out }) };
}

/** The part of a row left of `column`, where every letter takes one cell. */
function before(runs: Run[], column: number): Run[] {
  let from = 0;
  return runs.flatMap((run) => {
    const text = run.text.slice(0, Math.max(0, column - from));
    from += run.cells;
    return text ? [{ ...run, text, cells: text.length }] : [];
  });
}

/** In the page: the rows on screen, as runs of cells that look the same. */
function look() {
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
  const screen = Array.from({ length: terminal.rows }, (_, y) => {
    const line = buffer.getLine(buffer.baseY + y);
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
  return { screen, cursor: hidden ? undefined : [buffer.cursorX, buffer.cursorY] };
}
