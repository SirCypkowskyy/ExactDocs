// A real Codex session for the intro film: a home of its own with one MCP server, ours, and nothing
// of its owner's setup but the login.
import { mkdirSync, realpathSync, symlinkSync, writeFileSync } from "node:fs";
import { homedir } from "node:os";
import { dirname } from "node:path";
import type { Page } from "@playwright/test";
import { Terminal } from "./terminal";

const COLUMNS = 84;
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
animations = false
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

/** Asks Codex `question`; gives its session from the question to the end of the answer, so without
 * the header above it and the notes about the account's limits, which can come before and after. */
export async function askCodex(
  page: Page,
  folder: string,
  server: { url: string; token: string },
  question: string,
) {
  const shop = realpathSync(folder);
  const home = dirname(shop); // videos.py removes it after the run
  mkdirSync(`${home}/.codex`);
  writeFileSync(`${home}/.codex/config.toml`, config(shop, server.url));
  symlinkSync(`${homedir()}/.codex/auth.json`, `${home}/.codex/auth.json`); // no copy of the login
  const setup = `export HOME='${home}' CODEX_HOME='${home}/.codex' EXACTDOCS_TOKEN='${server.token}'`;
  const terminal = await Terminal.open(page, shop, setup, COLUMNS);
  await terminal.answer();
  await terminal.say("clear; codex --strict-config --no-alt-screen --no-daemon\r");
  await terminal.line("Ask Codex to do anything").waitFor({ timeout: 90_000 });
  await terminal.say(question, 0.045);
  await terminal.say("\r");
  await terminal.line(/^ {2}Worked for \d/).waitFor({ timeout: 240_000 });
  const lines = await terminal.lines();
  Terminal.closeAll();
  const first = lines.findIndex(({ text }) => text.startsWith(`› ${question.slice(0, 40)}`));
  const own = lines.slice(
    first,
    lines.findIndex(({ text }) => /^ {2}Worked for \d/.test(text)),
  );
  if (first < 0 || own.some(({ text }) => /@|\/Users\/|\blimit\b/i.test(text))) {
    throw new Error("the session shows something of the account it ran on");
  }
  return [
    { text: "$ codex" },
    { text: "" },
    ...own.map((line) => ({ ...line, text: line.text.trimEnd() })),
  ];
}
