// A real shell in a pseudo-terminal, drawn by xterm.js in the recorded page: what a command
// prints is on screen as it comes, and take.ts records it like any other page.
import { spawn } from "node:child_process";
import type { Locator, Page } from "@playwright/test";
import type { Box } from "../videos/src/recording";
import type { Take } from "./take";

const XTERM = "node_modules/@xterm/xterm";
const ROWS = 24;
const COLUMNS = 108; // the longest command fits on one line

// Nothing else of the environment: it may have keys, and a program could print them.
const PASSED = ["PATH", "HOME", "LANG", "TMPDIR", "DOCKER_HOST", "DOCKER_CONTEXT", "DOCKER_CONFIG"];
const passed = Object.fromEntries(PASSED.map((name) => [name, process.env[name]]));
const shells = new Set<ReturnType<typeof spawn>>();

export class Terminal {
  private constructor(
    private readonly take: Take,
    private readonly shell: ReturnType<typeof spawn>,
  ) {}

  /** A bash with the prompt `$` in `cwd`; `setup` runs before anything is on screen. */
  static async open(take: Take, cwd: string, setup = ":"): Promise<Terminal> {
    const { page } = take;
    await page.setContent('<body style="margin: 0; padding: 105px 36px; background: white">');
    await page.addStyleTag({ path: `${XTERM}/css/xterm.css` });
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
      [ROWS, COLUMNS],
    );
    // Python has a pty in its standard library, Node doesn't.
    const bash = `stty rows ${ROWS} cols ${COLUMNS}; ${setup}; PS1='$ ' exec bash --norc --noprofile`;
    const pty = "import pty, sys; pty.spawn(['bash', '-c', sys.argv[1]])";
    const shell = spawn("python3", ["-c", pty, bash], {
      cwd,
      env: { ...passed, TERM: "xterm-256color", BASH_SILENCE_DEPRECATION_WARNING: "1" },
    });
    shells.add(shell);
    shell.stdout.on("data", (data: Buffer) => {
      take.exclusive(() => write(page, data)).catch(() => {}); // the page has closed
    });
    const terminal = new Terminal(take, shell);
    await terminal.line("$").waitFor();
    return terminal;
  }

  /** Ends every shell that is open. What runs in one gets a hangup, as when a window closes. */
  static closeAll() {
    for (const shell of shells) shell.kill();
    shells.clear();
  }

  /** The last line that contains `text`. */
  line(text: string | RegExp): Locator {
    return this.take.page.locator(".xterm-rows > div").filter({ hasText: text }).last();
  }

  /** Where `text` is on its line. */
  async part(text: string): Promise<Box> {
    const line = this.line(text);
    const box = await line.boundingBox();
    const at = (await line.innerText()).indexOf(text);
    if (!box) throw new Error(`${text} is not in the terminal`);
    const cell = box.width / COLUMNS;
    return { ...box, x: box.x + at * cell, width: text.length * cell };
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
}

/** Writes to the screen; the body has `data-idle` once nothing has been written for 2 seconds. */
const write = (page: Page, data: Buffer) =>
  page.evaluate(
    (base64) =>
      new Promise<void>((done) => {
        const { body } = document;
        delete body.dataset.idle;
        clearTimeout((window as any).idle);
        (window as any).idle = setTimeout(() => body.setAttribute("data-idle", ""), 2000);
        const bytes = Uint8Array.from(atob(base64), (c) => c.charCodeAt(0));
        (window as any).terminal.write(bytes, done);
      }),
    data.toString("base64"),
  );
