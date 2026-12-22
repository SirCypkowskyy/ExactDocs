// A real shell in a pseudo-terminal, drawn by xterm.js in the recorded page: what a command
// prints is on screen as it comes, and take.ts records it like any other page. A long session can
// also run first and be replayed for the scenes.
import { spawn } from "node:child_process";
import type { Locator, Page } from "@playwright/test";
import type { Box, Line } from "../videos/src/recording";
import type { Take } from "./take";

const XTERM = "node_modules/@xterm/xterm";
const ROWS = 24;
const COLUMNS = 108; // for the wide output of an agent
const ROW = 25; // its height in pixels

// Nothing else of the environment: it may have keys, and a program could print them.
// Claude Code looks for its login in the keychain under USER.
const PASSED = "PATH HOME USER LANG TMPDIR DOCKER_HOST DOCKER_CONTEXT DOCKER_CONFIG".split(" ");
const passed = Object.fromEntries(PASSED.map((name) => [name, process.env[name]]));
const shells = new Set<ReturnType<typeof spawn>>();

/** What was written to a terminal, each time in milliseconds with the bytes in base64. Every part
 * ends where the program waited for its user. */
export type Session = [number, string][][];

/** Draws an empty terminal on the page. Its first `header` rows are above the frame and hidden. */
async function draw(page: Page, header: number, columns = COLUMNS) {
  const top = 105 - header * ROW;
  await page.setContent(
    `<body style="margin: 0; padding: ${top}px 36px 105px; background: white">`,
  );
  await page.addStyleTag({ path: `${XTERM}/css/xterm.css` });
  const hidden = `.xterm-rows > div:nth-child(-n + ${header})`;
  await page.addStyleTag({
    content: `${hidden} { visibility: hidden } .xterm .scrollbar { display: none !important }`,
  });
  await page.addScriptTag({ path: `${XTERM}/lib/xterm.js` });
  await page.evaluate(
    ([rows, cols]) => {
      const terminal = new (window as any).Terminal({
        rows,
        cols,
        fontSize: 21,
        fontFamily: "'JetBrains Mono', Menlo, 'DejaVu Sans Mono', monospace",
        theme: {
          background: "#ffffff",
          foreground: "#17171a",
          cursor: "#17171a",
          selectionBackground: "#fcefc4",
        },
      });
      terminal.open(document.body);
      terminal.focus();
      (window as any).terminal = terminal;
    },
    [ROWS + header, columns],
  );
}

const write = (page: Page, base64: string) =>
  page.evaluate(
    (data) =>
      new Promise<void>((done) => {
        const bytes = Uint8Array.from(atob(data), (c) => c.charCodeAt(0));
        (window as any).terminal.write(bytes, done);
      }),
    base64,
  );

export class Screen {
  constructor(protected readonly take: Take) {}

  /** The last line that contains `text`. */
  line(text: string | RegExp): Locator {
    return this.take.page.locator(".xterm-rows > div").filter({ hasText: text }).last();
  }

  /** Where the last `text` is on its line. */
  async part(text: RegExp): Promise<Box> {
    const line = this.line(text);
    const box = await line.boundingBox();
    const found = text.exec(await line.innerText());
    if (!box || !found) throw new Error(`${text} is not in the terminal`);
    const cell = box.width / COLUMNS;
    return { ...box, x: box.x + found.index * cell, width: found[0].length * cell };
  }

  /** All text so far, also what has left the screen. */
  text = async () => (await this.lines()).map((line) => line.text).join("\n");

  /** Every line in xterm's buffer, with where it is bold. */
  lines = (): Promise<Line[]> =>
    this.take.page.evaluate(() => {
      const { active } = (window as any).terminal.buffer;
      return Array.from({ length: active.length }, (_, y) => {
        const line = active.getLine(y);
        const text: string = line.translateToString(true);
        const bold = Array.from(text, (_, x) => (line.getCell(x)?.isBold() ? "b" : " ")).join("");
        return { text, ...(bold.includes("b") && { bold }), ...(line.isWrapped && { folded: true }) };
      });
    });
}

export class Terminal extends Screen {
  /** What has been written since the terminal opened. */
  readonly session: Session = [[]];

  private constructor(
    take: Take,
    private readonly shell: ReturnType<typeof spawn>,
  ) {
    super(take);
  }

  /** A bash with the prompt `$` in `cwd`; `setup` runs before anything is on screen. */
  static async open(take: Take, cwd: string, setup = ":", header = 0, columns = COLUMNS): Promise<Terminal> {
    const { page } = take;
    await draw(page, header, columns);
    // Python has a pty in its standard library, Node doesn't.
    const size = `stty rows ${ROWS + header} cols ${columns}`;
    const bash = `${size}; ${setup}; PS1='$ ' exec bash --norc --noprofile`;
    const pty = "import pty, sys; pty.spawn(['bash', '-c', sys.argv[1]])";
    const shell = spawn("python3", ["-c", pty, bash], {
      cwd,
      // Its history is its own: nothing of the owner's is in it, and nothing goes there.
      env: { ...passed, HISTFILE: "/dev/null", TERM: "xterm-256color", BASH_SILENCE_DEPRECATION_WARNING: "1" },
    });
    shells.add(shell);
    const terminal = new Terminal(take, shell);
    shell.stdout.on("data", (data: Buffer) => {
      const bytes = data.toString("base64");
      terminal.session.at(-1)?.push([Date.now(), bytes]);
      take.exclusive(() => write(page, bytes)).catch(() => {}); // the page has closed
    });
    await terminal.line(/^\$/).waitFor({ state: "attached" }); // it may be in the hidden rows
    return terminal;
  }

  /** Ends every shell that is open. What runs in one gets a hangup, as when a window closes. */
  static closeAll() {
    for (const shell of shells) shell.kill();
    shells.clear();
  }

  /** Types `text`, a picture for each letter; `hidden` is typed at once, for a password. */
  async type(text: string, { key = 0.05, hidden = false } = {}) {
    if (hidden) this.shell.stdin?.write(text);
    else {
      for (const letter of text) {
        this.shell.stdin?.write(letter);
        await this.take.page.waitForTimeout(30); // the shell's echo
        this.take.wait(key);
        await this.take.picture();
      }
    }
  }

  async enter() {
    this.shell.stdin?.write("\r");
    await this.take.page.waitForTimeout(100);
    this.take.wait(0.2);
    await this.take.picture();
  }

  /** For a session: types `text` without pictures, then waits until the program is silent. */
  async say(text: string, key = 0) {
    for (const letter of key ? text : [text]) {
      this.shell.stdin?.write(letter);
      await this.take.page.waitForTimeout(key * 1000);
    }
    const started = Date.now();
    const silent = () => Date.now() - Math.max(started, this.session.at(-1)?.at(-1)?.[0] ?? 0);
    while (silent() < 3000) {
      if (this.shell.exitCode !== null) throw new Error("the shell has ended");
      if (Date.now() - started > 240_000) throw new Error("the program doesn't stop writing");
      await this.take.page.waitForTimeout(100);
    }
  }

  /** What is written from now on is another part of the session. */
  next = () => this.session.push([]);
}

/** A session that has run, shown at the pace of the scenes. */
export class Replay extends Screen {
  private at = 0;

  private constructor(
    take: Take,
    private readonly parts: Session,
    private readonly header: number,
  ) {
    super(take);
  }

  /** The screen after the first part of `session`. */
  static async open(take: Take, [first, ...parts]: Session, header: number): Promise<Replay> {
    await draw(take.page, header);
    for (const [, bytes] of first) await write(take.page, bytes);
    return new Replay(take, parts, header);
  }

  /** Goes on until `text` is written, or to the end of the part, in `seconds` of the video.
   * Everything the program wrote is shown, in its order. Only the times change: a wait is a second
   * at most, and the rest is fitted into `seconds`. */
  play(seconds: number, text?: RegExp) {
    const { page } = this.take;
    const [part] = this.parts;
    return this.take.fitted(seconds, async (picture) => {
      let time = 0;
      let found = false;
      while (this.at < part.length && !found) {
        const [written, bytes] = part[this.at];
        time += Math.min(written - (part[this.at - 1]?.[0] ?? written), 1000);
        await write(page, bytes);
        await page.evaluate(() => (window as any).terminal.scrollToBottom());
        this.at++;
        if (part[this.at]?.[0] - written < 20) continue; // one change of the screen
        await picture(time / 1000);
        found = !!text?.test(await this.text());
      }
      if (text && !found) throw new Error(`the session doesn't show ${text} here`);
      if (this.at === part.length) {
        this.parts.shift();
        this.at = 0;
      }
      return time / 1000;
    });
  }

  /** Scrolls back in half a second, until the last line with `text` has `above` lines over it. */
  async scrollTo(text: string, above = 0) {
    const lines = (await this.text()).split("\n");
    const to = lines.findLastIndex((line) => line.includes(text)) - above - this.header;
    await this.take.fitted(0.5, async (picture) => {
      const steps = 10;
      for (let step = 1; step <= steps; step++) {
        await this.take.page.evaluate(
          ([line, left]) => {
            const { terminal } = window as any;
            const { viewportY } = terminal.buffer.active;
            terminal.scrollLines(Math.min(0, Math.round((line - viewportY) / left)));
          },
          [to, steps - step + 1],
        );
        await picture(step);
      }
      return steps;
    });
  }
}
