// The scenes of the walkthrough videos, in the order of videos/scenes.json, which has their
// callouts and lengths. A test records the scenes in its title; take.ts says how.
import { spawnSync } from "node:child_process";
import { existsSync, readFileSync, writeFileSync } from "node:fs";
import { homedir } from "node:os";
import { basename, dirname, resolve } from "node:path";
import { type Browser, expect, type Locator, type Page, test } from "@playwright/test";
import { FOLDERS } from "../videos/src/demo";
import { type Box, STAGE } from "../videos/src/recording";
import { boxOf, Components, saveTerminal, textIn } from "./capture";
import { Film } from "./film";
import { signIn } from "./helpers";
import { env, stableContext } from "./stable";
import { checkText, Take } from "./take";
import { Replay, type Session, Terminal } from "./terminal";

const USER = env("SHOTS_USER");
const PASSWORD = env("SHOTS_PASSWORD");
const GIT = "https://github.com/SirCypkowskyy/acme-payments"; // the demo repository (videos/README.md)
const CLONE = `${GIT}.git`; // what the Code button gives, and the form gets
const PAYMENTS = "/sircypkowskyy/acme-payments";

const SHOP = env("SHOP_FOLDER"); // videos.py removes it, and the token in it, after the run

test.beforeEach(({ context }) => stableContext(context, true));
test.afterEach(() => Terminal.closeAll());

/** Opens a menu of the top bar, which opens under the pointer, and clicks one of its links. */
async function menu(take: Take, name: string, item: RegExp) {
  await take.move(take.page.getByRole("button", { name, exact: true }));
  const link = take.page.getByRole("navigation", { name: "Main" }).getByRole("link", { name: item });
  await link.waitFor();
  await take.settle();
  await take.click(link);
}

// The new videos: components and terminal text, which videos/src composes (videos/README.md).

test("setup 1-2: docker run", async ({ page }) => {
  const docker = (...args: string[]) => spawnSync("docker", args).status === 0;
  test.skip(!docker("info"), "Docker is not running");
  const image = "ghcr.io/sircypkowskyy/exactdocs:latest";
  if (!docker("pull", "-q", image)) throw new Error(`can't pull ${image}`);
  // The README's command is on screen. What runs is the same image under a name of this run, on a
  // free port of this machine only: `exactdocs` may be someone's server, and this one has no admin.
  const name = basename(dirname(SHOP));
  const run = `docker() { command docker run -d --name ${name} -p 127.0.0.1::3000 -v ${name}:/data ${image}; }`;
  try {
    const terminal = await Terminal.open(new Take(page, "setup"), SHOP, `${run}; export -f docker`);
    await terminal.say(
      `docker run -d \\\n  --name exactdocs \\\n  -p 3000:3000 \\\n  -v exactdocs-data:/data \\\n  ${image}\n`,
      0.02,
    );
    await terminal.line(/^[0-9a-f]{64}/).waitFor();
    await saveTerminal("docker-run", terminal);
  } finally {
    Terminal.closeAll();
    const removed = docker("rm", "-f", name) && docker("volume", "rm", "-f", name);
    expect.soft(removed, `remove the container and the volume ${name} yourself`).toBe(true);
  }
});

const REPOSITORY = GIT.replace("https://github.com/", "");

/** A page of GitHub as a visitor sees it, who isn't signed in. */
async function onGitHub(browser: Browser, path: string, width: number): Promise<Page> {
  const visitor = await browser.newContext({
    colorScheme: "dark",
    deviceScaleFactor: 3,
    viewport: { width, height: 1000 },
  });
  const page = await visitor.newPage();
  await page.goto(`https://github.com/${path}`);
  await page.waitForLoadState("networkidle");
  return page;
}
/** Saves what is in `area`; only the text in it is checked. */
const saveArea = (to: Components, page: Page, name: string, area: Box, parts: Record<string, Box> = {}) =>
  to.area(name, area, parts, async () => checkText(await textIn(page, area)));

test("setup 1: the command in the README on GitHub", async ({ browser }) => {
  // The page of the file: the front page of the repository cuts the line off at every width. This
  // width leaves just enough room for the line and the copy button.
  const page = await onGitHub(browser, "SirCypkowskyy/ExactDocs/blob/main/README.md#quick-start", 1408);
  const article = page.locator("article");
  const block = article.locator("pre").first();
  await expect(block).toContainText("docker run -d --name exactdocs");
  await page.mouse.wheel(0, (await boxOf(block)).y - 420);
  await expect.poll(async () => Math.round((await boxOf(block)).y)).toBe(420);
  const { x, y } = await boxOf(block);
  const { width } = await boxOf(article.locator("h2").first());
  const area = { x: x - 24, y: y - 170, width: width + 48, height: 560 };
  const components = new Components(page, "github");
  await saveArea(components, page, "readme", area);
  // A triple click selects the line. The block's copy button would copy the `uvx` line as well.
  await page.mouse.click(x + 200, y + 26, { clickCount: 3 });
  const selected = await page.evaluate(() => {
    const range = getSelection()!.getRangeAt(0);
    const { x, y, width, height } = range.getClientRects()[0];
    return { text: range.toString(), box: { x, y, width, height } };
  });
  const recorded = JSON.parse(readFileSync("../videos/public/terminals/docker-run.json", "utf-8"));
  const typed = recorded
    .slice(0, 5)
    .map(({ text }: { text: string }) => text.replace(/^[$>] +|\\$/g, "").trim());
  expect(selected.text.trim()).toBe(typed.join(" "));
  await page.mouse.move(5, 5);
  await saveArea(components, page, "selected", area, { command: selected.box });
  await page.context().close();
});

test("add-library 2-5: the demo repository on GitHub", async ({ browser }) => {
  const front = await onGitHub(browser, REPOSITORY, 1100);
  const components = new Components(front, "demo-repository");
  const code = front.getByRole("button", { name: "Code", exact: true });
  const button = await boxOf(code);
  // Below the name of the repository, which has its owner's picture, down to the end of the address.
  const shown = { x: 0, y: button.y - 14, width: button.x + button.width + 32, height: 206 };
  await saveArea(components, front, "front", shown, { code: button });
  await code.click();
  const copy = front.getByRole("button", { name: /^Copy/ }).filter({ visible: true }).first();
  const address = front.locator("#clone-with-https");
  await expect(address).toHaveValue(CLONE);
  const parts = { code: button, address: await boxOf(address), copy: await boxOf(copy) };
  await saveArea(components, front, "code", shown, parts);
  await copy.click();
  await front.mouse.move(5, 5);
  await saveArea(components, front, "copied", shown, parts);
  await front.context().close();

  const tags = await onGitHub(browser, `${REPOSITORY}/tags`, 740);
  const list = tags.locator(".Box").filter({ hasText: "v1.4.0" }).first();
  const row = async (tag: string) => boxOf(list.locator(".Box-row").filter({ hasText: tag }));
  const whole = await boxOf(list);
  await saveArea(components.on(tags), tags, "tags", whole, {
    "v1.4.0": await row("v1.4.0"),
    "v1.3.0": await row("v1.3.0"),
  });
  await tags.context().close();

  // The file is one long line, which GitHub's own view option folds.
  const file = await onGitHub(browser, `${REPOSITORY}/blob/v1.4.0/context7.json`, 740);
  await file.getByRole("button", { name: /More file actions/ }).first().click();
  await file.getByText("Wrap lines").click();
  await file.keyboard.press("Escape");
  const text = file.locator("#LC1");
  await expect.poll(async () => (await text.boundingBox())?.height ?? 0).toBeGreaterThan(80);
  const { x, y, width, height } = await boxOf(text);
  const paths = await text.evaluate((line) => {
    const all = line.textContent ?? "";
    const [from, to] = [all.indexOf('"folders"'), all.indexOf('"rules"') - 2];
    const range = document.createRange();
    const texts = document.createTreeWalker(line, NodeFilter.SHOW_TEXT);
    for (let at = 0; texts.nextNode(); ) {
      const node = texts.currentNode as Text;
      if (from >= at && from < at + node.length) range.setStart(node, from - at);
      if (to > at && to <= at + node.length) range.setEnd(node, to - at);
      at += node.length;
    }
    const { x, y, width, height } = range.getBoundingClientRect();
    return { x, y, width, height };
  });
  const lines = { x: x - 60, y: y - 14, width: width + 72, height: height + 28 };
  await saveArea(components.on(file), file, "context7", lines, { paths });
  await file.context().close();
});

/** Puts a card on the ground of the page: the video draws it on a panel, and lights that. */
const onGround = (card: Locator) =>
  card.evaluate((element) => {
    (element as HTMLElement).style.background = "var(--background)";
  });

test.describe("components", () => {
  test.use({ deviceScaleFactor: 3, colorScheme: "dark", viewport: { width: 760, height: 900 } });

  test("setup 3-6: the first visit", async ({ page }) => {
    await page.goto("/");
    const components = new Components(page, "setup");
    const title = page.getByRole("heading", { name: "Create the admin account" });
    const create = page.getByRole("button", { name: "Create account and sign in" });
    const password = page.getByLabel("Password", { exact: true });
    await create.waitFor();
    const card = title.locator("xpath=ancestor::*[.//form][1]");
    await components.save("first-visit", card, { title, create });

    const field = password.locator("..");
    const parts = { input: password, hint: page.locator("#password-hint") };
    await password.focus();
    await components.save("password-0", field, parts, 4);
    const groups = PASSWORD.match(/.{1,6}/g) ?? [];
    for (const [i, letters] of groups.entries()) {
      await page.keyboard.type(letters);
      await components.save(`password-${i + 1}`, field, parts, 4);
    }
    await page.getByLabel("Username").fill(USER);
    await page.getByLabel("Repeat the password").fill(PASSWORD);
    await create.click();
    const add = page.getByRole("link", { name: "Add library" }).last();
    const none = page.getByText("No libraries yet");
    await add.waitFor();
    await page.setViewportSize({ width: 600, height: 900 });
    const empty = none.locator("xpath=ancestor::*[contains(@class,'border')][1]");
    await components.save("no-libraries", empty, { none, add });
    await components.save("add-button", add);
  });

  test("add-library 3-10: the form, the import and the versions", async ({ page }) => {
    const [narrow, wide] = [620, 820].map((width) => ({ width, height: 2400 }));
    await page.setViewportSize(wide);
    await signIn(page, USER, PASSWORD);
    const components = new Components(page, "add-library");
    await page.getByRole("link", { name: "Add library" }).last().click();
    const url = page.getByLabel("Repository address");
    const isPrivate = page.getByLabel("This repository is private");
    const address = isPrivate.locator("xpath=../../..");
    const check = page.getByRole("button", { name: "Check repository" });
    await components.save("address-empty", address, { url, private: isPrivate }, 4);
    await components.save("check", check);
    await url.fill(CLONE);
    await components.save("address-pasted", address, { url }, 4);
    await isPrivate.check();
    const token = page.locator("#credential");
    await components.save("address-private", address, { url, token, private: isPrivate }, 4);
    await isPrivate.uncheck();
    await check.click();
    const found = page.getByText(/Found on GitHub/);
    await found.waitFor();
    await components.save("address-found", address, { url, found, private: isPrivate }, 4);

    await page.setViewportSize(narrow);
    const version = page.getByRole("combobox", { name: "Version to import" });
    const pinned = page.getByText(/^The version is pinned/);
    const picker = [page.getByText("Version to import", { exact: true }), version, pinned];
    await components.save("version-main", picker, { version }, 4);
    await version.selectOption("tag:v1.4.0");
    await components.save("version-v1.4.0", picker, { version, pinned }, 4);

    await page.locator("summary").first().click();
    const only = page.getByLabel("Only these paths");
    const without = page.getByLabel("Leave out");
    const preview = page.getByRole("button", { name: "Preview", exact: true });
    const paths = [page.getByText("Only these paths", { exact: true }), only, without];
    await page.setViewportSize(wide);
    await components.save("paths-empty", paths, { only, without }, 4);
    await preview.click();
    const files = page.getByRole("region", { name: "Files to import" });
    await expect(without).toHaveValue(/archive/);
    await components.save("paths-filled", paths, { only, without }, 4);
    const config = page.getByText(/This repository has a context7\.json/);
    const card = config.locator("xpath=ancestor::div[contains(@class,'rounded')][1]");
    await onGround(card);
    const [title, rules] = [card.getByText("Acme Payments", { exact: true }), card.getByText(/rules are shown/)];
    await components.save("context7", card, { title, rules });

    // src/demo.ts has the folders and their files: the video draws the tree larger than it is here.
    const count = files.getByText(/files match/);
    const folders = async () => {
      const text = (await files.getByText(/^docs\//).first().locator("xpath=ancestor::ul[last()]").innerText())
      return [...text.matchAll(/(\w+\/)\s*\((\d+)\)/g)].map(([, name, files]) => [name, Number(files)]);
    };
    await expect(count).toHaveText(`${FOLDERS.reduce((sum, { files }) => sum + files, 0)} files match.`);
    for (const { folder, files } of FOLDERS) {
      if (folder === "docs/*.md") continue; // the rest: the files that are in no folder
      expect(await folders()).toContainEqual([folder.replace("docs/", ""), files]);
    }
    await page.setViewportSize({ width: 360, height: 3000 });
    const field = [page.getByText("Leave out", { exact: true }), without];
    await without.click();
    await page.keyboard.press("ControlOrMeta+ArrowDown");
    await components.save("leave-0", field, {}, 4);
    for (const [i, letters] of ["\ndocs", "/lega", "cy/"].entries()) {
      await page.keyboard.type(letters);
      await components.save(`leave-${i + 1}`, field, {}, 4);
    }
    await page.setViewportSize(narrow);
    await preview.click();
    await count.filter({ hasText: "11 files" }).waitFor();

    // What the import shows on its way, for as long as it takes.
    await page.getByRole("button", { name: "Add library", exact: true }).click();
    const heading = page.getByRole("heading", { name: /^Import(ing|ed) / });
    const status = heading.locator("xpath=ancestor::section[1]");
    const seen = new Set<string>();
    while (!seen.has("imported")) {
      const text = await status.innerText();
      const state = Object.entries({
        "import-queued": "Waiting for a free worker",
        "import-running": "of 11 files",
        imported: "11 files imported",
      }).find(([, words]) => text.includes(words))?.[0];
      if (!state || seen.has(state)) continue;
      const { x, y, width } = await boxOf(status);
      const area = { x: x - 4, y: y - 4, width: width + 8, height: 138 };
      await components.area(state, area, {}, async () => checkText(text));
      seen.add(state);
    }
    expect([...seen], "the import was too quick for a picture: record it again").toHaveLength(3);

    await page.goto("/jobs");
    const job = page.getByRole("list", { name: "Jobs" }).getByRole("listitem").filter({ hasText: "import" });
    await components.save("job", job.first(), { done: job.first().getByText("succeeded") });

    await page.setViewportSize(wide); // narrower, the table is a list
    await page.goto(`/libraries${PAYMENTS}/settings#versions-heading`);
    const versions = page.getByRole("region", { name: "Versions" });
    await versions.getByRole("button", { name: "Add a version" }).click();
    const another = versions.getByRole("combobox", { name: "Version to import" });
    await another.selectOption("tag:v1.3.0");
    const add = versions.getByRole("button", { name: "Add version", exact: true });
    const form = add.locator("xpath=ancestor::*[.//select][1]");
    await onGround(form.locator("xpath=ancestor-or-self::*[contains(@class,'bg-')][1]"));
    const same = versions.getByText(/same paths and tag rules/);
    await components.save("add-version", form, { version: another, same, add });
    await components.save("versions-one", versions.getByRole("table"));
    await add.click();
    const older = versions.getByRole("rowheader", { name: /v1\.3\.0/ });
    await older.waitFor();
    const newer = versions.getByRole("rowheader", { name: /v1\.4\.0/ });
    await components.save("versions-two", versions.getByRole("table"), { older, newer });
  });
});

test("read-search 1-7: the reader, search and the playground", async ({ page }) => {
  await signIn(page, USER, PASSWORD);
  const take = new Take(page, "read-search");
  const payments = page.getByRole("link", { name: "Acme Payments", exact: true });
  await payments.waitFor();
  await take.scene(1, async () => {
    const column = page.getByRole("columnheader", { name: "Default version" });
    take.pointerAt(300, 600);
    await take.move(payments);
    take.say();
    await take.move(page.getByRole("row", { name: /Acme Payments/ }).getByText("v1.4.0"));
    await take.point(column, "above");
  });
  await take.scene(2, async () => {
    await take.click(payments);
    take.say();
    await take.click(page.getByRole("treeitem", { name: "docs", exact: true }));
    await take.click(page.getByRole("treeitem", { name: "guide", exact: true }));
    const article = page.getByRole("treeitem", { name: "Installing Acme Payments" });
    await take.click(article);
    await take.point(article, "right");
  });
  await take.scene(3, async () => {
    const heading = page.getByRole("link", { name: "Docker", exact: true });
    await take.click(heading);
    take.say();
    await take.point(heading, "left");
  });
  const change = page.getByRole("button", { name: /Change version/ });
  await take.scene(4, async () => {
    await take.click(change);
    await take.click(page.getByRole("list", { name: "Versions" }).getByText("v1.3.0"));
    const command = page.getByText("docker pull registry.acme.invalid/payments:1.3");
    await take.follow(command, 0.3);
    take.say();
    await take.scroll(command, 300); // the file tree stays beside it, with the new path
    await take.point(page.getByRole("treeitem", { name: "Installing Acme Payments" }));
  });
  await take.scene(5, async () => {
    await take.type(page.getByRole("searchbox", { name: "Search all libraries" }), "retry");
    await page.keyboard.press("Enter");
    const count = page.getByText(/in 2 libraries/);
    await count.waitFor();
    take.wait(0.2);
    await take.settle();
    await take.zoom(count);
    take.wait(0.8);
    await take.point(count);
  });
  await take.scene(6, async () => {
    await take.zoom();
    await menu(take, "Tools", /^Playground/);
    await take.type(page.getByLabel("Query", { exact: true }), "which python version", 0.06);
    take.say();
    await take.click(page.getByRole("button", { name: /^Libraries/ }));
    await take.click(page.getByRole("option", { name: PAYMENTS }));
    await page.keyboard.press("Escape");
    await take.move(page.getByLabel("Mode", { exact: true })); // hybrid, the default here
    const compare = page.getByRole("checkbox", { name: "Compare two modes side by side" });
    await take.click(compare);
    await take.choose(page.getByLabel("Compare with", { exact: true }), "bm25");
    await take.point(page.getByText("Compare two modes side by side"), "right");
  });
  await take.scene(7, async () => {
    await take.click(page.getByRole("button", { name: "Search", exact: true }));
    const lists = page.getByRole("list", { name: /results$/ });
    await expect(lists).toHaveCount(2);
    take.wait(0.2);
    await take.settle();
    take.say();
    await take.scroll(lists.first().getByRole("listitem").first());
    await take.point(lists.first().getByRole("listitem").first());
  });
});

test("connect-agent 1-2: a token for one client", async ({ page }) => {
  // The checkout's own command, under the name it has once it is installed.
  const uvx = `uvx() { shift; uv run --quiet --project '${resolve("..")}' exactdocs "$@"; }`;
  const take = new Take(page, "connect-agent");
  const terminal = await Terminal.open(take, SHOP, `${uvx}; export -f uvx`);
  await terminal.say(
    "uvx exactdocs config \\\n  --client claude \\\n  --url http://localhost:3000 \\\n  --username maya \\\n  --new-token > .mcp.json\n",
    0.02,
  );
  await terminal.line("Password:").waitFor();
  await terminal.say(`${PASSWORD}\n`);
  await terminal.line("created token").waitFor();
  await saveTerminal("agent-config", terminal);
});

test("connect-agent 3: the token on the Account page", async ({ page }) => {
  await signIn(page, USER, PASSWORD);
  await page.goto("/account");
  const token = page.getByText("mcp-claude", { exact: true });
  await token.waitFor();
  const take = new Take(page, "connect-agent");
  await take.scene(3, async () => {
    take.pointerAt(1100, 640);
    await take.scroll(token);
    take.say();
    await take.move(token);
    await take.point(token);
  });
});

const HEADER = 4; // rows of Claude Code's header, which names the plan and the folder
const SESSION = "../videos/public/recordings/agent-session.json";

/** Asks a real Claude Code both questions, with nothing of its owner's setup but the login. */
async function ask(take: Take): Promise<Session> {
  const tools = (names: string) => names.split(" ").map((name) => `mcp__exactdocs__${name}`).join();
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
  const settings = `'{"theme": "light", "spinnerTipsEnabled": false}'`;
  const terminal = await Terminal.open(take, SHOP, `export ${quiet.join(" ")}`, HEADER);
  await terminal.say(
    `clear; claude --model claude-opus-5-6 --permission-mode manual --no-chrome --verbose --tools "" --disable-slash-commands --setting-sources project --settings ${settings} --strict-mcp-config --mcp-config .mcp.json --allowedTools ${allowed} --disallowedTools ${others}\r`,
  );
  if (await terminal.line("trust this folder").count()) {
    await terminal.say("\x1b[B"); // it is new, and has only our .mcp.json
    await terminal.line(/❯ Yes, I trust/).waitFor({ state: "attached" });
    await terminal.say("\r");
  }
  for (const question of [
    "How do I start the Acme Payments sandbox with Docker in v1.3.0, and in v1.4.0? Give the file and commit for each.",
    "Add v2.2.0 of /acme/store and tell me when it is imported.",
  ]) {
    terminal.next();
    await terminal.say(question, 0.045);
    terminal.next();
    await terminal.say("\r");
  }
  const config = JSON.parse(readFileSync(`${homedir()}/.claude.json`, "utf-8"));
  const text = (await terminal.text()).replace(/\s/g, "").toLowerCase();
  const account = Object.values(config.oauthAccount ?? {}).filter((v) => typeof v === "string");
  if (account.some((v) => v.length > 7 && text.includes(v.replace(/\s/g, "").toLowerCase()))) {
    throw new Error("the session shows something of the account it ran on");
  }
  Terminal.closeAll();
  return terminal.session;
}

// The session runs first, and the scenes replay it. It needs Claude Code signed in on this machine
// and spends its owner's usage, so it runs only when asked for. Uses the .mcp.json of scene 1.
test("connect-agent 4-10: the agent's session", async ({ page }) => {
  const take = new Take(page, "connect-agent");
  if (process.env.RECORD_AGENT) writeFileSync(SESSION, JSON.stringify(await ask(take)));
  test.skip(!existsSync(SESSION), "there is no session: set RECORD_AGENT=1 (videos/README.md)");
  const session = await Replay.open(take, JSON.parse(readFileSync(SESSION, "utf-8")), HEADER);
  await take.scene(4, async () => {
    await session.play(5.3);
    await take.point(session.line(/^❯\sHow do I/));
  });
  await take.scene(5, async () => {
    await session.play(1.2, /Versions: /);
    take.say();
    await take.point(await session.part(/library ID: \/sircypkowskyy\/acme-payments/), "right");
  });
  await take.scene(6, async () => {
    await session.play(2.3, /payments\/v1\.4\.0"/);
    take.say();
    await take.point(session.line('payments/v1.4.0"'));
  });
  await take.scene(7, async () => {
    await session.play(1.5, /"commit_sha"/);
    await session.scrollTo('"commit_sha"', 7); // the result is longer than the screen
    take.say();
    await take.point(await session.part(/"commit_sha": \S+/), "right");
  });
  await take.scene(8, async () => {
    await session.play(2);
    const text = await session.text();
    const commits = [...text.matchAll(/"commit_sha":\s*"(\w{7})/g)].map(([, commit]) => commit);
    const answer = text.slice(text.lastIndexOf("\n⏺"));
    const facts = ["payments:1.3", "payments:1.4", "guide/setup.md", "guide/install.md"];
    expect(new Set(commits).size).toBe(2);
    for (const fact of [...facts, ...commits]) expect(answer).toContain(fact);
    await session.scrollTo("⏺");
    take.say();
    await take.point(await session.part(/Commit: \w+/), "right");
  });
  await take.scene(9, async () => {
    await session.play(2.9);
    await session.play(2.2, /queued/);
    await take.point(session.line("queued"));
  });
  await take.scene(10, async () => {
    await session.play(3.5);
    take.say();
    await take.point(session.line("succeeded:"), "above");
  });
  await saveTerminal("agent-session", session, HEADER);
});

test("team 1-7: accounts, rules, sharing and jobs", async ({ page, browser }) => {
  await signIn(page, USER, PASSWORD);
  const take = new Take(page, "team");
  const tab = (name: string) =>
    page.getByRole("navigation", { name: "Users views" }).getByRole("link", { name });
  const row = (name: string) => page.getByRole("row", { name: new RegExp(name) });
  await take.scene(1, async () => {
    take.pointerAt(1000, 600);
    await menu(take, "Admin", /^Users/);
    take.say();
    await take.point(page.getByRole("columnheader", { name: "Sign-in" }), "above");
  });
  await take.scene(2, async () => {
    await take.click(tab("Role rules"));
    take.say();
    await take.point(page.getByRole("table", { name: "Role rules" }));
  });
  await take.scene(3, async () => {
    await take.click(tab("Accounts"));
    const role = row("lena").getByText(/contributor on/);
    await take.move(role);
    take.say();
    await take.point(role);
  });
  await take.scene(4, async () => {
    await take.click(tab("API tokens"));
    take.say();
    await take.point(page.getByRole("columnheader", { name: "Sort by Owner" }), "above");
  });
  await page.goto("/libraries/acme/store/sharing");
  const share = page.getByRole("button", { name: "Share", exact: true });
  await share.waitFor();
  take.cut();
  await take.scene(5, async () => {
    take.pointerAt(1000, 600);
    await take.click(share);
    const dialog = page.getByRole("dialog");
    await take.type(dialog.getByLabel("Username"), "theo", 0.1);
    await take.click(dialog.getByRole("button", { name: "Share", exact: true }));
    await take.follow(row("theo"), 0.4);
    take.say();
    await take.point(row("theo"));
  });

  const theo = await browser.newContext();
  await stableContext(theo, true);
  const his = await theo.newPage();
  await signIn(his, "theo", PASSWORD);
  const store = his.getByRole("link", { name: "Acme Store", exact: true });
  await store.waitFor();
  const hisTake = new Take(his, "team");
  await hisTake.scene(6, async () => {
    hisTake.pointerAt(1000, 600);
    await hisTake.move(store);
    await hisTake.point(store);
  });
  await theo.close();

  await page.goto("/");
  await page.getByRole("link", { name: "Acme Store", exact: true }).waitFor();
  take.cut();
  await take.scene(7, async () => {
    take.pointerAt(1000, 600);
    // Started just before the page opens: it watches a running import closely (#1060).
    await page.evaluate(() =>
      fetch("/api/v1/libraries/acme/store/versions", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ ref: "v2.2.0" }),
      }),
    );
    await menu(take, "Tools", /^Jobs/);
    take.say();
    const job = row("v2\\.2\\.0.* import");
    await take.follow(job.getByText("succeeded"), 2.4);
    await take.point(job);
  });
});

test.describe("films", () => {
  test.use({ deviceScaleFactor: 3, colorScheme: "dark", viewport: STAGE });

  test("add-library 2-5: from GitHub to the paths, in one take", async ({ browser, page }) => {
    const visitor = await browser.newContext({ deviceScaleFactor: 3, colorScheme: "dark", viewport: STAGE });
    const hub = await visitor.newPage();
    await hub.goto(GIT);
    await hub.waitForLoadState("networkidle");
    const film = new Film(hub, "add-library");
    // Down to the name of the repository: above it is GitHub's own bar for visitors.
    const name = hub.getByRole("link", { name: "acme-payments", exact: true }).first();
    const top = (await boxOf(name)).y - 12;
    await hub.evaluate((y) => scrollTo({ top: y, behavior: "instant" }), top);
    const code = hub.getByRole("button", { name: "Code", exact: true });
    const address = hub.locator("#clone-with-https");
    const copy = hub.getByRole("button", { name: /^Copy/ }).filter({ visible: true }).first();
    await film.still("hub", { code });
    await film.motion("hub-hover", () => code.hover(), 0.2);
    await film.motion("hub-open", () => code.click(), 0.35, { code, address, copy }, address);
    await expect(address).toHaveValue(CLONE);
    await film.motion("hub-copy-hover", () => copy.hover(), 0.15);
    await film.motion("hub-copied", () => copy.click(), 0.1); // GitHub's "Copied!" is gone after 2 s
    await expect(hub.locator("[data-component=Tooltip]", { hasText: "Copied!" })).toBeVisible();
    await visitor.close();

    await signIn(page, USER, PASSWORD);
    await page.mouse.move(900, 500);
    film.on(page);
    const add = page.getByRole("link", { name: "Add library" }).first();
    await film.still("libraries", { add });
    await film.motion("libraries-hover", () => add.hover(), 0.2);
    const field = page.getByLabel("Repository address");
    await film.motion("add", () => add.click(), 0.6, { field }, field);
    await film.motion("field", () => field.click(), 0.2);
    const check = page.getByRole("button", { name: "Check repository" });
    const mine = page.getByRole("checkbox", { name: "This repository is private" });
    await film.motion("pasted", () => field.fill(CLONE), 0.1, { field, check, private: mine });
    await film.motion("check-hover", () => check.hover(), 0.2);
    const token = page.getByLabel("Access token");
    await film.motion("check-leave", () => page.mouse.move(700, 440), 0.15);
    await film.motion("private-hover", () => mine.hover(), 0.15);
    await film.motion("private", () => mine.click(), 0.4, { token, private: mine }, token);
    await film.motion("public", () => mine.click(), 0.4, { check });
    await film.motion("check-again", () => check.hover(), 0.2);
    await film.waiting("checking", () => check.click(), 0.6);
    const found = page.getByText(/Found on GitHub/);
    const version = page.getByRole("combobox", { name: "Version to import" });
    await film.motion("found", async () => {}, 0.6, { found, version }, version);
    // The address goes under the bar at the top, whole.
    const { y, height } = await boxOf(field);
    await film.scroll("to-version", y + height - 57, 0.8, { version });
    await film.motion("version-hover", () => version.hover(), 0.15);
    const preview = page.getByRole("button", { name: "Preview", exact: true });
    await film.motion("version", () => version.selectOption("tag:v1.4.0"), 0.2, { version, preview });
    await film.motion("preview-hover", () => preview.hover(), 0.2);
    await film.waiting("previewing", () => preview.click(), 0.6);
    const paths = page.getByLabel("Only these paths");
    const without = page.getByLabel("Leave out");
    await film.motion("paths", async () => {}, 0.6, { paths, without }, paths);
    await expect(paths).toHaveValue("docs/");
    const note = page.getByText("This repository has a context7.json.").locator("..");
    await film.still("end", { paths, without, note });
    await film.scroll("to-note", (await boxOf(note)).y - 285, 1, { note });
    await film.scroll("to-paths", (await boxOf(paths)).y - 190, 1, { paths, without });
  });
});
