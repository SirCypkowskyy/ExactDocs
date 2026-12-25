// A real shell in a pseudo-terminal, drawn by xterm.js in a page: its buffer has what the programs
// left on screen, line by line.
import { spawn } from "node:child_process";
import { readFileSync } from "node:fs";
import type { Locator, Page } from "@playwright/test";
import type { Line } from "../videos/src/recording";

const XTERM = "node_modules/@xterm/xterm";
const FONT =
  "../videos/node_modules/@fontsource-variable/jetbrains-mono/files/jetbrains-mono-latin-wght-normal.woff2";
const ROWS = 24;
/** Of the terminal in the videos: the programs ask for its background and mix their own colours with it. */
const LOOK = {
  fontFamily: "Mono, Menlo, monospace",
  fontSize: 20,
  theme: { background: "#141417", foreground: "#f3f1ec" },
};

// Nothing else of the environment: it may have keys, and a program could print them.
// Claude Code looks for its login in the keychain under USER.
const PASSED = "PATH HOME USER LANG TMPDIR DOCKER_HOST DOCKER_CONTEXT DOCKER_CONFIG".split(" ");
const passed = Object.fromEntries(PASSED.map((name) => [name, process.env[name]]));
const shells = new Set<ReturnType<typeof spawn>>();

/** A new terminal in `page`. */
export async function draw(page: Page, columns: number, rows: number) {
  await page.setContent("<body></body>");
  await page.addStyleTag({ path: `${XTERM}/css/xterm.css` });
  const font = readFileSync(FONT).toString("base64");
  const face = `@font-face { font-family: Mono; src: url(data:font/woff2;base64,${font}); }`;
  await page.addStyleTag({ content: `${face} body { margin: 0; background: #141417; }` });
  await page.addScriptTag({ path: `${XTERM}/lib/xterm.js` });
  await page.evaluate(
    async ([rows, cols, look]) => {
      await document.fonts.load("20px Mono");
      const terminal = new (window as any).Terminal({ rows, cols, scrollback: 10_000, ...look });
      terminal.open(document.body);
      (window as any).terminal = terminal;
    },
    [rows, columns, LOOK] as const,
  );
}

export const write = (page: Page, base64: string) =>
  page.evaluate(
    (data) =>
      new Promise<void>((done) => {
        const bytes = Uint8Array.from(atob(data), (c) => c.charCodeAt(0));
        (window as any).terminal.write(bytes, done);
      }),
    base64,
  );

export class Terminal {
  private written = Date.now();
  private drawn: Promise<unknown> = Promise.resolve();
  /** Every byte the programs wrote, in base64, and when, in milliseconds. */
  readonly bytes: [at: number, base64: string][] = [];

  private constructor(
    private readonly page: Page,
    private readonly shell: ReturnType<typeof spawn>,
  ) {}

  /** A bash with the prompt `$` in `cwd`; `setup` runs before anything is on screen. */
  static async open(page: Page, cwd: string, setup: string, columns: number, rows = ROWS) {
    await draw(page, columns, rows);
    // Python has a pty in its standard library, Node doesn't.
    const bash = `stty rows ${rows} cols ${columns}; ${setup}; PS1='$ ' exec bash --norc --noprofile`;
    const pty = "import pty, sys; pty.spawn(['bash', '-c', sys.argv[1]])";
    const shell = spawn("python3", ["-c", pty, bash], {
      cwd,
      // Its history is its own: nothing of the owner's is in it, and nothing goes there.
      env: {
        ...passed,
        HISTFILE: "/dev/null",
        TERM: "xterm-256color",
        COLORTERM: "truecolor",
        BASH_SILENCE_DEPRECATION_WARNING: "1",
      },
    });
    shells.add(shell);
    const terminal = new Terminal(page, shell);
    shell.stdout.on("data", (data: Buffer) => {
      terminal.written = Date.now();
      const base64 = data.toString("base64");
      terminal.bytes.push([terminal.written, base64]);
      terminal.drawn = terminal.drawn.then(() => write(page, base64)).catch(() => {}); // the page has closed
    });
    await terminal.line(/^\$/).waitFor();
    return terminal;
  }

  /** Ends every shell that is open. What runs in one gets a hangup, as when a window closes. */
  static closeAll() {
    for (const shell of shells) shell.kill();
    shells.clear();
  }

  /** Answers what a program asks its terminal: where the cursor is, which colours it has. */
  async answer() {
    await this.page.exposeFunction("answer", (text: string) => this.shell.stdin?.write(text));
    await this.page.evaluate(() => (window as any).terminal.onData((window as any).answer));
  }

  /** The last line on screen that contains `text`. */
  line = (text: string | RegExp): Locator =>
    this.page.locator(".xterm-rows > div").filter({ hasText: text }).last();

  /** Sends `text` and waits for nothing: a program with an animation is never silent. */
  press = (text: string) => this.shell.stdin?.write(text);

  /** Types `text` as a hand does, never two letters in the same rhythm. */
  async type(text: string) {
    for (const [i, letter] of [...text].entries()) {
      this.press(letter);
      await this.page.waitForTimeout(
        [42, 61, 48, 75, 39, 55, 68][i % 7] + (letter === " " ? 30 : 0),
      );
    }
  }

  /** Types `text`, a letter in `key` seconds, then waits until the program is silent. */
  async say(text: string, key = 0) {
    for (const letter of key ? text : [text]) {
      this.shell.stdin?.write(letter);
      await this.page.waitForTimeout(key * 1000);
    }
    const started = Date.now();
    while (Date.now() - Math.max(started, this.written) < 3000) {
      if (this.shell.exitCode !== null) throw new Error("the shell has ended");
      if (Date.now() - started > 240_000) throw new Error("the program doesn't stop writing");
      await this.page.waitForTimeout(100);
    }
    await this.drawn;
  }

  /** Every line so far, also what has left the screen. */
  lines = (): Promise<Line[]> =>
    this.page.evaluate(() => {
      const { active } = (window as any).terminal.buffer;
      return Array.from({ length: active.length }, (_, y) => {
        const line = active.getLine(y);
        const text: string = line.translateToString(true);
        return { text, ...(line.isWrapped && { folded: true }) };
      });
    });

  text = async () => (await this.lines()).map((line) => line.text).join("\n");
}
