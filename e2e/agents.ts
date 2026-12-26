// Real sessions of Claude Code and Codex for the intro film: every byte they write to the terminal,
// with its time. Both get the ExactDocs server and nothing of their owner's setup but the login.
import { mkdirSync, realpathSync, symlinkSync, writeFileSync } from "node:fs";
import { homedir } from "node:os";
import { dirname } from "node:path";
import type { Page } from "@playwright/test";
import { Terminal } from "./terminal";

export const COLUMNS = 84;
export const ROWS = 28;

export interface Server {
  url: string;
  token: string;
}
interface Agent {
  /** Shell commands that are run before anything is on screen. The shell that follows is a new one:
   * a function has to be exported, or the program starts without its limits. */
  setup: (shop: string, server: Server) => string;
  start: string;
  /** What is on screen when it can be asked, and when it has answered. */
  ready: string;
  done: RegExp;
}

const TOOLS = "resolve-library-id query-docs read_chunk";
const OTHERS =
  "list_libraries list_articles article_outline read_article search_docs search_all_docs view_article view_search add_docs import_status";
const named = (names: string) =>
  names
    .split(" ")
    .map((name) => `mcp__exactdocs__${name}`)
    .join();
/** Its own switches for a session that others see, and against what comes from the account. */
const QUIET = [
  "IS_DEMO=1",
  "CLAUDE_CODE_HIDE_CWD=1",
  "CLAUDE_CODE_DISABLE_ALTERNATE_SCREEN=1",
  "CLAUDE_CODE_DISABLE_AUTO_MEMORY=1",
  "CLAUDE_CODE_DISABLE_CLAUDE_MDS=1",
  "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1",
  "CLAUDE_CODE_DISABLE_TERMINAL_TITLE=1",
  "CLAUDE_CODE_ENABLE_PROMPT_SUGGESTION=false",
];
const CLAUDE = `--model claude-opus-5-6 --permission-mode manual --no-chrome --tools "" --disable-slash-commands --setting-sources project --settings '{"theme":"dark","spinnerTipsEnabled":false}' --strict-mcp-config --mcp-config .mcp.json --allowedTools ${named(TOOLS)} --disallowedTools ${named(OTHERS)}`;

const OFF =
  "apps plugins memories hooks shell_tool unified_exec computer_use browser_use in_app_browser image_generation goals daemon_auto_start pets tool_suggest";
const config = (shop: string, url: string) => `
model = "gpt-6.3-astra"
approval_policy = "never"
sandbox_mode = "read-only"
web_search = "disabled"
check_for_update_on_startup = false
cli_auth_credentials_store = "file"
analytics.enabled = false
history.persistence = "none"

[tui]
show_tooltips = false
notifications = false
alternate_screen = "never"

[features]
${OFF.split(" ")
  .map((name) => `${name} = false`)
  .join("\n")}

[projects."${shop}"]
trust_level = "trusted"

[mcp_servers.exactdocs]
url = "${url}/mcp"
bearer_token_env_var = "EXACTDOCS_TOKEN"
default_tools_approval_mode = "approve"
`;

const AGENTS: Record<"claude" | "codex", Agent> = {
  claude: {
    setup: (shop, { url, token }) => {
      const headers = { Authorization: `Bearer ${token}` };
      const mcpServers = { exactdocs: { type: "http", url: `${url}/mcp`, headers } };
      writeFileSync(`${shop}/.mcp.json`, JSON.stringify({ mcpServers }));
      return `export ${QUIET.join(" ")}; claude() { command claude ${CLAUDE}; }; export -f claude`;
    },
    start: "claude",
    ready: "manual mode on",
    done: /· done /,
  },
  codex: {
    setup: (shop, { url, token }) => {
      const home = dirname(shop); // videos.py removes it after the run
      mkdirSync(`${home}/.codex`, { recursive: true });
      writeFileSync(`${home}/.codex/config.toml`, config(shop, url));
      symlinkSync(`${homedir()}/.codex/auth.json`, `${home}/.codex/auth.json`); // no copy of the login
      const own = `HOME='${home}' CODEX_HOME='${home}/.codex' EXACTDOCS_TOKEN='${token}'`;
      return `export ${own}; codex() { command codex --strict-config --no-alt-screen --no-daemon; }; export -f codex`;
    },
    start: "codex",
    ready: "Ask Codex to do anything",
    done: /^ {2}Worked for \d/,
  },
};

/** Starts `agent`, asks it `question` if there is one, and gives all it wrote. `look` is called when
 * something is to be seen: at the start, while it works and at the end. */
export async function record(
  page: Page,
  folder: string,
  name: keyof typeof AGENTS,
  server: Server,
  question: string,
  look: (moment: string) => Promise<unknown>,
) {
  const agent = AGENTS[name];
  const shop = realpathSync(folder);
  const terminal = await Terminal.open(page, shop, agent.setup(shop, server), COLUMNS, ROWS);
  await terminal.answer();
  if (name === "claude") {
    // The first start asks if the folder can be trusted, and says where it is.
    terminal.press("claude\r");
    await terminal.line("trust this folder").waitFor({ timeout: 90_000 });
    await page.waitForTimeout(1500); // keys that come with the dialog are dropped
    terminal.press("\x1b[B");
    await terminal.line(/❯ Yes, I trust/).waitFor();
    await page.waitForTimeout(1000);
    terminal.press("\r");
    await terminal.line(/mode on/).waitFor({ timeout: 90_000 });
    await page.waitForTimeout(2000);
    terminal.press("\x03");
    await page.waitForTimeout(400);
    terminal.press("\x03");
    await terminal.line(/^\$\s*$/).waitFor({ timeout: 30_000 });
  }
  const first = terminal.bytes.length;
  terminal.press("clear\r");
  await page.waitForTimeout(1500);
  try {
    await terminal.type(agent.start);
    terminal.press("\r");
    await terminal.line(agent.ready).waitFor({ timeout: 90_000 });
    await page.waitForTimeout(3000);
    await look("start");
    if (question) {
      await terminal.type(question);
      await page.waitForTimeout(600);
      await look("question");
      terminal.press("\r");
      const over = Date.now() + 240_000;
      for (let i = 0; Date.now() < over; i++) {
        await page.waitForTimeout(2500);
        if (i % 2 === 0) await look(`works-${i / 2}`);
        if ((await terminal.text()).split("\n").some((line) => agent.done.test(line))) break;
      }
      await page.waitForTimeout(3000);
      await look("end");
    }
  } catch (error) {
    console.error(error); // what there is of a paid session is kept
  }
  const lines = await terminal.lines();
  Terminal.closeAll();
  const start = terminal.bytes[first][0];
  const bytes = terminal.bytes.slice(first).map(([at, data]) => [at - start, data] as const);
  return { columns: COLUMNS, rows: ROWS, bytes, lines };
}
