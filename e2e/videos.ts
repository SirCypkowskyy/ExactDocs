// Records the walkthrough videos: the films of their pages (film.ts) and the text of their terminals
// (terminal.ts). videos/src/<video>-cues.ts says when each piece plays (videos/README.md).
import { spawnSync } from "node:child_process";
import { existsSync, readFileSync, writeFileSync } from "node:fs";
import { homedir } from "node:os";
import { basename, dirname, resolve } from "node:path";
import { type Browser, expect, type Locator, type Page, request, test } from "@playwright/test";
import { type Line, STAGE } from "../videos/src/recording";
import { record } from "./agents";
import { boxOf, Lifts, saveLines } from "./capture";
import { Film } from "./film";
import { signIn } from "./helpers";
import { replay } from "./replay";
import { env, serverUrl, stable, stableContext } from "./stable";
import { Terminal } from "./terminal";

const USER = env("SHOTS_USER");
const PASSWORD = env("SHOTS_PASSWORD");
const GIT = "https://github.com/SirCypkowskyy/acme-payments"; // the demo repository (videos/README.md)
const CLONE = `${GIT}.git`; // what the Code button gives, and the form gets
const PAYMENTS = "/sircypkowskyy/acme-payments";

const SHOP = env("SHOP_FOLDER"); // videos.py removes it, and the token in it, after the run

test.beforeEach(({ context }) => stableContext(context, true));
test.afterEach(() => Terminal.closeAll());

/** The command of the README, which the terminal gets too, a flag in each line. */
const RUN =
  "docker run -d --name exactdocs -p 3000:3000 -v exactdocs-data:/data ghcr.io/sircypkowskyy/exactdocs:latest";

test("setup 1-2: a container, and a new one for its volume", async ({ page }) => {
  test.setTimeout(10 * 60_000); // a busy computer starts a container slowly
  const docker = (...args: string[]) => spawnSync("docker", args).status === 0;
  test.skip(!docker("info"), "Docker is not running");
  const image = RUN.split(" ").at(-1) ?? "";
  if (!docker("pull", "-q", image)) throw new Error(`can't pull ${image}`);
  // The README's command is on screen. What runs is the same image under a name of this run, on a
  // free port of this machine only: `exactdocs` may be someone's server, and this one has no admin.
  const name = basename(dirname(SHOP));
  const run = `command docker run -d --name ${name} -p 127.0.0.1::3000 -v ${name}:/data ${image}`;
  const rm = `command docker rm -f ${name} | sed s/${name}/exactdocs/`; // it prints the name
  const both = `docker() { if [ "$1" = run ]; then ${run}; else ${rm}; fi; }`;
  try {
    const terminal = await Terminal.open(page, SHOP, `${both}; export -f docker`, 66);
    await terminal.say(`${RUN.replace(/ (?=--name|-p|-v|ghcr)/g, " \\\n  ")}\n`, 0.02);
    await terminal.line(/^[0-9a-f]{64}/).waitFor({ timeout: 120_000 });
    await terminal.line(/^\$\s*$/).waitFor({ timeout: 120_000 }); // what is typed before the prompt shows twice
    await terminal.say("docker rm -f exactdocs\n", 0.02);
    await terminal.line(/^exactdocs/).waitFor({ timeout: 120_000 });
    await terminal.line(/^\$\s*$/).waitFor({ timeout: 120_000 });
    await terminal.say("\x1b[A\x1b[A"); // the first command again, as the shell remembers it
    await terminal.say("\r");
    await expect
      .poll(async () => (await terminal.text()).match(/^[0-9a-f]{64}$/gm)?.length, {
        timeout: 120_000,
      })
      .toBe(2);
    await terminal.line(/^\$\s*$/).waitFor({ timeout: 120_000 });
    saveLines("docker-run", await terminal.lines());
  } finally {
    Terminal.closeAll();
    const removed = docker("rm", "-f", name) && docker("volume", "rm", "-f", name);
    expect.soft(removed, `remove the container and the volume ${name} yourself`).toBe(true);
  }
});

const REPOSITORY = GIT.replace("https://github.com/", "");
const OLDER = "4c950dc86f0e80ed3d214a8aa73ff650339ff961"; // v1.3.0

/** What both agents are asked. */
const VERSIONS =
  "How do I start the Acme Payments sandbox with Docker in v1.3.0, and in v1.4.0? Give the file and commit for each.";
const COLUMNS = 84; // of the agent's terminal
const SESSION = "../videos/public/terminals/agent-session-whole.json";

/** Asks a real Claude Code both questions, with nothing of its owner's setup but the login. */
async function ask(page: Page): Promise<Line[]> {
  const tools = (names: string) =>
    names
      .split(" ")
      .map((name) => `mcp__exactdocs__${name}`)
      .join();
  const allowed = tools("resolve-library-id query-docs read_chunk add_docs import_status");
  const others = tools(
    "list_libraries list_articles article_outline read_article search_docs search_all_docs view_article view_search",
  );
  const quiet = [
    "IS_DEMO=1",
    "CLAUDE_CODE_DISABLE_ALTERNATE_SCREEN=1",
    "CLAUDE_CODE_DISABLE_AUTO_MEMORY=1",
    "CLAUDE_CODE_DISABLE_CLAUDE_MDS=1",
    "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1",
    "CLAUDE_CODE_DISABLE_TERMINAL_TITLE=1",
    "CLAUDE_CODE_ENABLE_PROMPT_SUGGESTION=false",
  ];
  const settings = `'{"theme": "dark", "spinnerTipsEnabled": false}'`;
  const terminal = await Terminal.open(page, SHOP, `export ${quiet.join(" ")}`, COLUMNS);
  await terminal.say(
    `clear; claude --model claude-opus-5-6 --permission-mode manual --no-chrome --verbose --tools "" --disable-slash-commands --setting-sources project --settings ${settings} --strict-mcp-config --mcp-config .mcp.json --allowedTools ${allowed} --disallowedTools ${others}\r`,
  );
  // Each step waits for what it needs on screen: on a busy computer, silence isn't the end of anything.
  await terminal.line("trust this folder").waitFor({ timeout: 90_000 });
  await terminal.say("\x1b[B"); // it is new, and has only our .mcp.json
  await terminal.line(/❯ Yes, I trust/).waitFor();
  await terminal.say("\r");
  await terminal.line("manual mode on").waitFor({ timeout: 90_000 });
  const questions = [VERSIONS, "Add v2.2.0 of /acme/store and tell me when it is imported."];
  for (const [i, question] of questions.entries()) {
    await terminal.say(question, 0.045);
    await terminal.say("\r");
    const answered = async () => (await terminal.text()).split("· done ").length > i + 1;
    for (let wait = 0; wait < 120 && !(await answered()); wait++) await page.waitForTimeout(1000);
  }
  const lines = await terminal.lines();
  Terminal.closeAll();
  return lines;
}

/** The session without what is above its first question, Claude Code's header, which names the plan
 * and the folder. The command that starts it is there without the flags that keep the owner's setup out. */
function asked(lines: Line[]): Line[] {
  const own = lines.slice(lines.findIndex(({ text }) => /^❯ How do I/.test(text)));
  const text = own
    .map((line) => line.text)
    .join("")
    .replace(/\s/g, "")
    .toLowerCase();
  const { oauthAccount } = JSON.parse(readFileSync(`${homedir()}/.claude.json`, "utf-8"));
  const account = Object.values(oauthAccount ?? {}).filter((v) => typeof v === "string");
  if (account.some((v) => v.length > 7 && text.includes(v.replace(/\s/g, "").toLowerCase()))) {
    throw new Error("the session shows something of the account it ran on");
  }
  return [
    { text: "$ claude" },
    { text: "" },
    ...own.map((line) => ({ ...line, text: line.text.trimEnd() })),
  ];
}

const GITHUB = { width: 1024, height: 536 }; // STAGE's shape, and as wide as a file's page needs

/** A page of GitHub as a visitor sees it, who isn't signed in, from the name of the repository on:
 * above it is GitHub's own bar for visitors. */
async function visit(browser: Browser, path: string, viewport = GITHUB): Promise<Page> {
  const visitor = await browser.newContext({ colorScheme: "dark", deviceScaleFactor: 3, viewport });
  const page = await visitor.newPage();
  await page.goto(`https://github.com/${path}`);
  await page.waitForLoadState("networkidle");
  await toName(page);
  return page;
}
async function toName(page: Page) {
  const name = page
    .locator("header")
    .getByRole("link", { name: /^(acme-payments|ExactDocs)$/ })
    .first();
  const { y } = await boxOf(name);
  await page.evaluate((by) => scrollBy({ top: by, behavior: "instant" }), y - 12);
}

/** Collects what the server really answers about the next job while it runs, and gives the page one
 * answer after the other at the film's pace: the job is over before the page asks a second time.
 * What it returns films them: the job starts, it is through its files, it is done. */
async function replayed(page: Page) {
  const answers: { state: string; done: number; total: number }[] = [];
  const polls = /\/api\/v1\/jobs\/(?!latest)[^/?]+$/;
  let shown = 0;
  let done: Promise<void> | undefined;
  const collect = async (url: string) => {
    let last = "";
    while (!/succeeded|failed|cancelled/.test(answers.at(-1)?.state ?? "")) {
      const answer = await (await page.context().request.get(url)).json();
      const text = JSON.stringify(answer);
      if (text !== last) answers.push(answer);
      last = text;
    }
  };
  await page.route(polls, async (route) => {
    done ??= collect(serverUrl(route));
    while (!answers.length) await page.waitForTimeout(10);
    await route.fulfill({ json: stable(answers[Math.min(shown, answers.length - 1)], true) });
  });
  return async (film: (state: string, next: () => Promise<unknown>) => Promise<void>) => {
    while (!done) await page.waitForTimeout(50);
    await done;
    const states = {
      starts: answers.findIndex(({ state, total }) => state === "running" && !total),
      files: answers.findLastIndex(
        ({ state, done, total }) => state === "running" && done && done === total,
      ),
      done: answers.length - 1,
    };
    if (Math.min(...Object.values(states)) < 0)
      throw new Error("the job was too quick: record it again");
    for (const [state, i] of Object.entries(states)) {
      shown = i;
      await film(state, async () => {
        await page.waitForResponse(polls);
        await page.waitForTimeout(50); // drawn
      });
    }
    await page.unroute(polls);
  };
}

/** A menu gives the focus back to its button, which then has a ring and a tooltip. */
const blur = (page: Page) => page.evaluate(() => (document.activeElement as HTMLElement).blur());

/** Hides the columns that the table of the page has no room for in this window. */
const hide =
  (page: Page, ...columns: string[]) =>
  async () => {
    await page.getByRole("button", { name: "Columns" }).click();
    for (const column of columns)
      await page.getByRole("menuitemcheckbox", { name: column }).click();
    await page.keyboard.press("Escape");
    await expect(page.getByRole("menu")).toHaveCount(0);
    await blur(page);
  };

/** Asks for v2.2.0 of Acme Store as an agent does, over MCP. */
async function add(token: string) {
  const mcp = await request.newContext({
    baseURL: env("EXACTDOCS_URL"),
    extraHTTPHeaders: {
      authorization: `Bearer ${token}`,
      accept: "application/json, text/event-stream",
    },
  });
  const call = (id: number, method: string, params: object) =>
    mcp.post("/mcp", { data: { jsonrpc: "2.0", id, method, params } });
  const clientInfo = { name: "recorder", version: "1" };
  await call(1, "initialize", { protocolVersion: "2025-06-18", capabilities: {}, clientInfo });
  const params = { name: "add_docs", arguments: { source: "/acme/store", ref: "v2.2.0" } };
  const answer = await call(2, "tools/call", params);
  if (!(await answer.text()).includes("queued")) throw new Error("the import is not queued");
}

test.describe("films", () => {
  test.use({ deviceScaleFactor: 3, colorScheme: "dark" });

  test("setup 1-6: from the README to the first visit", async ({ browser, page }) => {
    const hub = await visit(browser, "SirCypkowskyy/ExactDocs/blob/main/README.md#quick-start", {
      width: 1040,
      height: 544,
    });
    const film = new Film(hub, "setup");
    await hub
      .getByRole("button", { name: /Collapse file tree/i })
      .filter({ visible: true })
      .first()
      .click();
    const block = hub.locator("article pre").first();
    await expect(block).toContainText(RUN);
    await hub.evaluate(
      (y) => scrollBy({ top: y, behavior: "instant" }),
      (await boxOf(block)).y - 165,
    );
    await film.still("readme");
    const { x, y } = await boxOf(block);
    await film.motion("selected", () => hub.mouse.click(x + 200, y + 26, { clickCount: 3 }), 0.1);

    film.on(page);
    await page.goto("/");
    const user = page.getByLabel("Username");
    await user.waitFor();
    await film.still("first-visit");
    await film.click("user", user, 0.2);
    await film.type("maya", USER);
    await film.click("password", page.getByLabel("Password", { exact: true }), 0.2);
    await film.type("typed", PASSWORD);
    await film.click("repeat", page.getByLabel("Repeat the password"), 0.2);
    await film.motion("repeated", () => page.keyboard.insertText(PASSWORD), 0.1);
    const none = page.getByText("No libraries yet");
    await film.ask(
      "creating",
      page.getByRole("button", { name: "Create account and sign in" }),
      0.4,
    );
    await film.motion("libraries", async () => {}, 0.4, {}, none);
    await film.hover("none", none);
    const add = page.getByRole("link", { name: "Add library" }).last();
    await film.click("add", add, 0.6, page.getByLabel("Repository address"));
  });

  test("add-library 1-11: from GitHub to two versions", async ({ browser, page }) => {
    const hub = await visit(browser, `${REPOSITORY}/tree/main/docs`);
    const film = new Film(hub, "add-library");
    await film.still("hub-docs");
    const root = hub.getByRole("link", { name: "acme-payments", exact: true }).last();
    const code = hub.getByRole("button", { name: "Code", exact: true });
    await film.hover("hub-hover", root);
    await film.motion(
      "hub",
      async () => {
        await root.click();
        await code.waitFor();
        await hub.waitForLoadState("networkidle");
        await toName(hub);
      },
      0.1,
    );
    const address = hub.locator("#clone-with-https");
    const copy = hub.getByRole("button", { name: /^Copy/ }).filter({ visible: true }).first();
    await film.click("hub-open", code, 0.35, address);
    await expect(address).toHaveValue(CLONE);
    await film.click("hub-copied", copy, 0.1); // GitHub's "Copied!" is gone after 2 s
    await expect(hub.locator("[data-component=Tooltip]", { hasText: "Copied!" })).toBeVisible();

    await signIn(page, USER, PASSWORD);
    await page.mouse.move(900, 500);
    film.on(page);
    await film.still("libraries");
    const field = page.getByLabel("Repository address");
    await film.click("add", page.getByRole("link", { name: "Add library" }).first(), 0.6, field);
    await film.click("field", field, 0.2);
    const check = page.getByRole("button", { name: "Check repository" });
    const mine = page.getByRole("checkbox", { name: "This repository is private" });
    await film.motion("pasted", () => field.fill(CLONE), 0.1);
    await film.hover("check-rest", check);
    await film.click("private", mine, 0.4, page.getByLabel("Access token"));
    await film.click("public", mine);
    await film.ask("checking", check);
    const version = page.getByRole("combobox", { name: "Version to import" });
    await film.motion("found", async () => {}, 0.6, {}, version);
    // The address goes under the bar at the top, whole.
    const { y, height } = await boxOf(field);
    await film.scroll("to-version", y + height - 57);
    await film.hover("version-hover", version);
    await film.motion("version", () => version.selectOption("tag:v1.4.0"), 0.2);
    const preview = page.getByRole("button", { name: "Preview", exact: true });
    await film.ask("previewing", preview);
    const paths = page.getByLabel("Only these paths");
    const without = page.getByLabel("Leave out");
    await film.motion("paths", async () => {}, 0.6, { target: paths }, paths);
    await expect(paths).toHaveValue("docs/");
    const note = page.getByText("This repository has a context7.json.").locator("..");
    await film.scroll("to-note", (await boxOf(note)).y - 297, 1, { target: note });

    const config = await visit(browser, `${REPOSITORY}/blob/v1.4.0/context7.json`);
    film.on(config);
    await film.still("config");
    const rules = config.getByText('"rules"').last();
    await film.scroll("config-rules", (await boxOf(rules)).y - 214);

    film.on(page);
    const files = page.getByRole("region", { name: "Files to import" });
    await film.hover("tree", files.getByText(/^legacy\//).first());
    await film.scroll(
      "to-leave-out",
      (await boxOf(page.getByText("Leave out", { exact: true }))).y - 62,
    );
    await film.click("leave-out", without, 0.2);
    await page.keyboard.press("ControlOrMeta+ArrowDown");
    await film.type("typed", "\ndocs/legacy/");
    await film.ask("leaving", preview, 0.4);
    const count = files.getByText("11 files match.");
    await film.motion("left", async () => {}, 0.4, { target: count }, count);
    const addLibrary = page.getByRole("button", { name: "Add library", exact: true });
    await film.scroll("to-add", (await boxOf(addLibrary)).y - 490);

    const first = await replayed(page);
    await film.click("import", addLibrary, 0.4, page.getByRole("heading", { name: /^Importing / }));
    await first((state, next) => film.motion(`import-${state}`, next, 0.3));

    await film.hover("tools", page.getByRole("button", { name: "Tools", exact: true }));
    const jobs = page
      .getByRole("navigation", { name: "Main" })
      .getByRole("link", { name: /^Jobs/ });
    const job = page.getByRole("row", { name: /v1\.4\.0.* import/ });
    await film.click("jobs", jobs, 0.4, job);
    await film.hover("job", job.getByText("succeeded"));

    await page.goto(`/libraries${PAYMENTS}/settings#versions-heading`);
    const versions = page.getByRole("region", { name: "Versions" });
    const another = versions.getByRole("button", { name: "Add a version" });
    await another.waitFor();
    await film.still("before-versions");
    await page.evaluate(() => scrollBy({ top: -6, behavior: "instant" })); // no slivers at the bottom
    await film.still("versions");
    const older = versions.getByRole("combobox", { name: "Version to import" });
    await film.click("another", another, 0.4, older);
    await film.hover("older-hover", older);
    await film.motion("older", () => older.selectOption("tag:v1.3.0"), 0.2);
    await film.ask(
      "adding",
      versions.getByRole("button", { name: "Add version", exact: true }),
      0.4,
    );
    const second = await replayed(page);
    await film.motion("added", async () => {}, 0.4, {}, versions.getByText(/^Importing/));
    await second((state, next) => film.motion(`added-${state}`, next, 0.3));
    await expect(versions.getByText("100%")).toHaveCount(2);
    await film.click("closed", versions.getByRole("button", { name: "Close" }));
    await page
      .getByRole("region", { name: /^Notifications/ })
      .getByRole("listitem")
      .first()
      .waitFor({ state: "hidden" });
    await film.hover("v1.3.0", versions.getByRole("rowheader", { name: /v1\.3\.0/ }));
    await film.hover("v1.4.0", versions.getByRole("rowheader", { name: /v1\.4\.0/ }));
    await page.goto("/");
    await film.still("list");
    await film.hover("commit", page.getByText("4d22cd3").first());
  });

  test("read-search 1-7: the reader, search and the playground", async ({ page }) => {
    await signIn(page, USER, PASSWORD);
    const film = new Film(page, "read-search");
    const payments = page.getByRole("link", { name: "Acme Payments", exact: true });
    const row = page.getByRole("row", { name: /Acme Payments/ });
    await payments.waitFor();
    await page.mouse.move(700, 470);
    await film.still("libraries");
    await film.hover("default", row.getByText("v1.4.0"));
    const folder = (name: string) => page.getByRole("treeitem", { name, exact: true });
    await film.open("library", payments, folder("docs"), 18);
    await film.scroll("to-tree", 142);
    await film.click("docs", folder("docs"));
    await film.click("guide", folder("guide"));
    const article = page.getByRole("treeitem", { name: "Installing Acme Payments" });
    const sections = page.locator("summary", { hasText: "On this page" });
    await film.click("article", article, 0.4, sections);
    const docker = page.getByRole("link", { name: "Docker", exact: true });
    await film.click("sections", sections, 0.3, docker);
    await film.click("docker", docker, 0.8);
    const change = page.getByRole("button", { name: /Change version/ });
    await film.click("picker", change);
    const older = page.getByRole("list", { name: "Versions" }).getByText("v1.3.0");
    const command = page.getByText("docker pull registry.acme.invalid/payments:1.3");
    await film.open("older", older, command, 28);
    await film.scroll("command", (await boxOf(command)).y - 332, 0.8, { target: command });

    const main = page.getByRole("navigation", { name: "Main" });
    const search = page.getByRole("main").getByRole("searchbox", { name: "Search all libraries" });
    await film.click("to-search", main.getByRole("link", { name: "Search" }), 0.4, search);
    await expect(search).toBeFocused();
    await film.type("retry", "retry");
    await film.waiting("searching", () => page.keyboard.press("Enter"), 0.4);
    await film.motion("found", async () => {}, 0.4, {}, page.getByText(/in 2 libraries/));

    await film.hover("tools", page.getByRole("button", { name: "Tools", exact: true }));
    const query = page.getByLabel("Query", { exact: true });
    await film.open("playground", main.getByRole("link", { name: /^Playground/ }), query, 24);
    await film.scroll("to-form", 86, 0.6);
    await film.click(
      "compare",
      page.getByRole("checkbox", { name: "Compare two modes side by side" }),
    );
    await film.hover("bm25", page.getByLabel("Compare with", { exact: true })); // the defaults here
    await film.hover("hybrid", page.getByLabel("Mode", { exact: true }));
    await film.click("query", query, 0.2);
    await film.type("question", "which python version");
    const only = page.getByRole("option", { name: PAYMENTS });
    await film.click("filter", page.getByRole("button", { name: /^Libraries/ }), 0.4, only);
    await film.click("only", only);
    await film.motion("filtered", () => page.keyboard.press("Escape"), 0.4);
    await film.ask("asking", page.getByRole("button", { name: "Search", exact: true }), 0.4);
    const lists = page.getByRole("list", { name: /results$/ });
    await film.motion("answers", () => expect(lists).toHaveCount(2), 0.5);
    const first = lists.first().getByRole("listitem").first();
    await film.scroll("ranks", (await boxOf(first)).y - 200, 0.8, { target: first });
  });

  test("intro 1: the parts that leave the page, in the light theme", async ({ browser }) => {
    const context = await browser.newContext({
      viewport: { width: 1440, height: 810 },
      deviceScaleFactor: 4,
      colorScheme: "light",
      reducedMotion: "reduce",
    });
    await stableContext(context, true);
    const page = await context.newPage();
    await signIn(page, USER, PASSWORD);
    const lifts = new Lifts(page, "intro-light");
    const change = page.getByRole("button", { name: /Change version/ });
    for (const [version, path] of [
      ["v1.4.0", "install"],
      ["v1.3.0", "setup"],
    ]) {
      await page.goto(`/libraries${PAYMENTS}?version=${version}&path=docs%2Fguide%2F${path}.md`);
      const command = page.getByText(/docker run --rm/).last();
      await command.waitFor();
      await page.waitForLoadState("networkidle");
      await page.evaluate(
        (y) => scrollTo({ top: y, behavior: "instant" }),
        (await boxOf(command)).y - 430,
      );
      await page.mouse.move(720, 5);
      const code = page.locator("figure, pre").filter({ has: command }).first();
      await lifts.take(version, { picker: change, code, command });
    }
    await change.click();
    const list = page.getByRole("list", { name: "Versions" });
    const rows = { older: list.getByText("v1.3.0"), newer: list.getByText("v1.4.0") };
    const menu = page
      .locator("[data-slot=popover-content], [role=dialog]")
      .filter({ has: list })
      .last();
    await page.mouse.move(720, 5);
    // The menu as it is before anybody points at a row.
    await page.waitForLoadState("networkidle");
    await page.evaluate(() => (document.activeElement as HTMLElement).blur());
    await expect(menu.locator(".animate-spin")).toHaveCount(0);
    await lifts.take("menu", { menu, picker: change, ...rows });
    await rows.older.hover();
    await lifts.take("menu-hover", { menu, ...rows });
    await page.goto("/account?tab=tokens");
    const config = page.locator("[data-tour=mcp-config] pre");
    await config.scrollIntoViewIfNeeded();
    await page.mouse.move(720, 5);
    await page.waitForLoadState("networkidle");
    await lifts.take("config", { config });
    lifts.save();
    await context.close();
  });

  for (const [scene, agent] of [
    [2, "claude"],
    [3, "codex"],
  ] as const) {
    test(`intro ${scene}: a session of ${agent}`, async ({ page }) => {
      const wanted = process.env.RECORD_AGENT; // "ask" asks a real model, on the login of who runs it
      test.skip(!wanted, "it starts a real agent");
      test.setTimeout(20 * 60_000);
      const api = await request.newContext({ baseURL: env("EXACTDOCS_URL") });
      await api.post("/api/v1/session", { data: { username: USER, password: PASSWORD } });
      const { token } = await (await api.post("/api/v1/tokens", { data: { name: agent } })).json();
      const folder = env("AGENT_FOLDER"); // private: the start screens name the account's plan
      await page.setViewportSize({ width: 1024, height: 800 });
      const look = (moment: string) =>
        page.screenshot({ path: `${folder}/${agent}-${moment}.png`, scale: "device" });
      const server = { url: env("EXACTDOCS_URL"), token };
      const session = await record(
        page,
        SHOP,
        agent,
        server,
        wanted === "ask" ? VERSIONS : "",
        look,
      );
      writeFileSync(`${folder}/${agent}.json`, JSON.stringify(session));
    });
  }

  test("intro 4: the pictures of both sessions", async ({ page }) => {
    const folder = process.env.AGENT_FOLDER;
    test.skip(!folder, "it needs the sessions of intro 2 and 3");
    for (const agent of ["claude", "codex"]) {
      const session = JSON.parse(readFileSync(`${folder}/${agent}.json`, "utf-8"));
      const screens = await replay(page, session);
      writeFileSync(`../videos/public/terminals/${agent}-screens.json`, JSON.stringify(screens));
    }
  });

  test("connect-agent 1-10: a client with a token of its own", async ({ page, browser }) => {
    test.setTimeout(20 * 60_000);
    await signIn(page, USER, PASSWORD);
    const film = new Film(page, "connect-agent");
    const main = page.getByRole("navigation", { name: "Main" });
    await page.getByRole("link", { name: "Acme Payments", exact: true }).waitFor();
    await page.mouse.move(700, 470);
    await film.still("libraries");
    const snippet = page.getByRole("region", { name: /config/i }).locator("code");
    const unused = page.getByRole("row", { name: /Cursor/ });
    await film.open("account", page.getByRole("link", { name: /^Connect an agent/ }), unused, 34);
    await film.scroll("to-config", (await boxOf(snippet)).y - 294);
    await film.still("config", { target: snippet });

    // The checkout's own command, under the name it has once it is installed.
    const uvx = `uvx() { shift; uv run --quiet --project '${resolve("..")}' exactdocs "$@"; }`;
    const shell = await browser.newPage();
    const terminal = await Terminal.open(shell, SHOP, `${uvx}; export -f uvx`, 66);
    await terminal.say(
      "uvx exactdocs config \\\n  --client claude \\\n  --url http://localhost:3000 \\\n  --username maya \\\n  --new-token > .mcp.json\n",
      0.02,
    );
    await terminal.line("Password:").waitFor();
    await terminal.say(`${PASSWORD}\n`);
    await terminal.line("created token").waitFor();
    saveLines("agent-config", await terminal.lines());
    const config = readFileSync(`${SHOP}/.mcp.json`, "utf-8");
    const token = /exd_[\w-]+/.exec(config)?.[0] ?? "";
    saveLines(
      "mcp-json",
      config
        .replace(token, "•".repeat(24))
        .split("\n")
        .map((text) => ({ text })),
    );

    await page.goto("/account");
    const mine = page.getByRole("row", { name: /mcp-claude/ });
    await mine.waitFor();
    await page.mouse.move(200, 420);
    await page.evaluate(() => scrollTo({ top: 102, behavior: "instant" })); // goto keeps the place it had
    await page.waitForTimeout(300);
    await film.still("tokens");
    await film.hover("last-used", page.getByRole("columnheader", { name: "Last used" }));
    await film.hover("never", unused.getByText("Never used"));
    await film.click("menu", unused.getByRole("button").last());

    const hub = await visit(browser, `${REPOSITORY}/blob/${OLDER}/docs/guide/setup.md`);
    film.on(hub);
    await film.still("hub");
    const pull = hub.getByText("docker pull registry.acme.invalid/payments:1.3").last();
    await film.scroll("hub-docker", (await boxOf(pull)).y - 300, 0.8, { target: pull });

    film.on(page);
    await page.goto(`/libraries${PAYMENTS}?version=v1.3.0&path=docs%2Fguide%2Fsetup.md`);
    await page.getByRole("heading", { name: "Installing Acme Payments" }).waitFor();
    await page.mouse.move(700, 100);
    await page.evaluate(() => scrollBy({ top: 28, behavior: "instant" }));
    await film.still("article");
    await film.click("picker", page.getByRole("button", { name: /Change version/ }));
    const newer = page.getByRole("list", { name: "Versions" }).getByText("v1.4.0");
    await film.open(
      "newer",
      newer,
      page.getByText("docker pull registry.acme.invalid/payments:1.4"),
      28,
    );

    // Without a session the text of the last one stays, and the recorder asks for the import.
    if (process.env.RECORD_AGENT) writeFileSync(SESSION, JSON.stringify(await ask(shell)));
    else await add(token);
    if (existsSync(SESSION))
      saveLines("agent-session", asked(JSON.parse(readFileSync(SESSION, "utf-8"))));

    await page.goto("/");
    await page.getByRole("link", { name: "Acme Store", exact: true }).waitFor();
    await film.hover("tools", page.getByRole("button", { name: "Tools", exact: true }));
    const job = page.getByRole("row", { name: /v2\.2\.0.* import/ });
    await film.open(
      "jobs",
      main.getByRole("link", { name: /^Jobs/ }),
      job,
      30,
      hide(page, "Progress", "Took"),
    );
    await film.hover("via", job.getByText("via MCP"));
    const store = page.getByRole("row", { name: /Acme Store/ });
    await film.click("home", main.getByRole("link", { name: "Libraries" }), 0.4, store);
    await film.hover("new", store.getByText("v2.2.0"));
  });

  test("team 1-7: accounts, rules, sharing and jobs", async ({ page, browser }) => {
    // STAGE's shape, and wide enough for his name in the header: it says whose window this is.
    const viewport = { width: 1280, height: 670 };
    const theo = await browser.newContext({ deviceScaleFactor: 3, colorScheme: "dark", viewport });
    await stableContext(theo, true);
    const his = await theo.newPage();
    await signIn(his, "theo", PASSWORD);
    await his.getByRole("link", { name: "Acme Payments", exact: true }).waitFor();
    await his.mouse.move(1070, 60);

    await signIn(page, USER, PASSWORD);
    const film = new Film(page, "team");
    const main = page.getByRole("navigation", { name: "Main" });
    const tab = (name: string) =>
      page.getByRole("navigation", { name: "Users views" }).getByRole("link", { name });
    const row = (name: string) => page.getByRole("row", { name: new RegExp(name) });
    const narrow = hide(page, "Last active", "Tokens");
    // The accounts name the provider once the app knows it, from the rules.
    await page.goto("/users");
    await tab("Role rules").click();
    await page.getByText("Acme SSO").first().waitFor();
    await main.getByRole("link", { name: "Libraries" }).click();
    await page.getByRole("link", { name: "Acme Store", exact: true }).waitFor();
    await page.mouse.move(700, 470);
    await film.still("libraries");
    await film.hover("admin", page.getByRole("button", { name: "Admin", exact: true }));
    await film.open("users", main.getByRole("link", { name: /^Users/ }), row("lena"), 24, narrow);
    await film.scroll("to-accounts", 108);
    await film.hover("sign-in", page.getByRole("columnheader", { name: "Sign-in" }));
    await film.hover("local", row("theo").getByText("Password"));
    await film.click(
      "rules",
      tab("Role rules"),
      0.4,
      page.getByRole("table", { name: "Role rules" }),
    );
    await film.hover("rule", page.getByText(/^contributor on/));
    await film.open("accounts", tab("Accounts"), row("lena"), 24, narrow);
    await film.scroll("to-lena", 108);
    await film.hover("lena", row("lena").getByText(/contributor on/));
    await film.click("menu", row("theo").getByRole("button").last());
    await film.hover("disable", page.getByRole("menuitem", { name: /^Disable/ }));
    await film.motion(
      "closed",
      async () => {
        await page.keyboard.press("Escape");
        await expect(page.getByRole("menu")).toHaveCount(0);
        await blur(page);
      },
      0.1,
    );
    await film.click(
      "tokens",
      tab("API tokens"),
      0.4,
      page.getByRole("columnheader", { name: /Owner/ }),
    );
    await film.hover("codex", row("Codex").getByText("theo"));

    await film.click("home", main.getByRole("link", { name: "Libraries" }), 0.4, row("Acme Store"));
    const sharing = page.getByRole("link", { name: "Share", exact: true });
    await film.click(
      "store",
      page.getByRole("link", { name: "Acme Store", exact: true }),
      0.4,
      sharing,
    );
    const share = page.getByRole("button", { name: "Share", exact: true });
    await film.click("sharing", sharing, 0.4, share);
    const dialog = page.getByRole("dialog");
    await film.click("dialog", share, 0.4, dialog);
    await film.click("name", dialog.getByLabel("Username"), 0.2);
    await film.type("theo", "theo");
    await film.hover("viewer", dialog.getByText(/^Finds, reads/));
    film.on(his);
    await film.still("his");
    film.on(page);
    await film.click(
      "shared",
      dialog.getByRole("button", { name: "Share", exact: true }),
      0.25,
      row("theo"),
    ); // before the toast goes

    film.on(his);
    const store = his.getByRole("link", { name: "Acme Store", exact: true });
    await film.motion("his-new", () => his.reload(), 0.4, {}, store);
    await film.hover("his-store", store);
    await theo.close();

    // A version that can't be imported: it has no docs.
    const omar = await request.newContext({
      baseURL: env("EXACTDOCS_URL"),
      extraHTTPHeaders: { cookie: env("OMAR_COOKIE") },
    });
    const added = await omar.post("/api/v1/libraries/acme/store/versions", {
      data: { ref: "v2.3.0" },
    });
    const { job_id } = await added.json();
    const state = async () => (await (await omar.get(`/api/v1/jobs/${job_id}`)).json()).state;
    await expect.poll(state).toBe("failed");
    await page
      .getByRole("region", { name: /^Notifications/ })
      .getByRole("listitem")
      .first()
      .waitFor({ state: "hidden" });
    film.on(page);
    const failed = row("v2\\.3\\.0.* import");
    await film.hover("tools", page.getByRole("button", { name: "Tools", exact: true }));
    await film.open(
      "jobs",
      main.getByRole("link", { name: /^Jobs/ }),
      failed,
      30,
      hide(page, "Took"),
    );
    await film.hover("version", failed.getByText("v2.3.0"));
    await film.hover("failed", failed.getByText("failed"));
    await film.motion(
      "reason",
      () => failed.getByText("no_articles").hover(),
      0.3,
      { target: failed.getByText("no_articles") },
      page.getByRole("tooltip"),
    );
  });
});
