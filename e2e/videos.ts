// The scenes of the walkthrough videos, in the order of videos/scenes.json, which has their
// callouts and lengths. A test records the scenes in its title; take.ts says how.
import { spawnSync } from "node:child_process";
import { existsSync, readFileSync, writeFileSync } from "node:fs";
import { homedir } from "node:os";
import { basename, dirname, resolve } from "node:path";
import { expect, test } from "@playwright/test";
import { Components, saveTerminal } from "./capture";
import { signIn } from "./helpers";
import { env, serverUrl, stableContext } from "./stable";
import { checkText, Take } from "./take";
import { Replay, type Session, Terminal } from "./terminal";

const USER = env("SHOTS_USER");
const PASSWORD = env("SHOTS_PASSWORD");
const GIT = "https://github.com/SirCypkowskyy/acme-payments"; // the demo repository (videos/README.md)
const PAYMENTS = "/sircypkowskyy/acme-payments";

const SHOP = env("SHOP_FOLDER"); // videos.py removes it, and the token in it, after the run

// The UI's own example address. The account is real and someone else's, so no video shows it.
const EXAMPLE = "https://github.com/acme/payments";

test.beforeEach(async ({ context }) => {
  await stableContext(context, true);
  await context.route("**/assets/*.js", async (route) => {
    const response = await route.fetch({ url: serverUrl(route) });
    const body = (await response.text()).replaceAll(EXAMPLE, GIT);
    await route.fulfill({ response, body });
  });
});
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

test("setup 1: the command in the README on GitHub", async ({ browser }) => {
  // The page of the file: the front page of the repository cuts the line off at every width.
  const wide = { width: 1480, height: 1000 };
  const visitor = await browser.newContext({ colorScheme: "dark", deviceScaleFactor: 3, viewport: wide });
  const page = await visitor.newPage();
  await page.goto("https://github.com/SirCypkowskyy/ExactDocs/blob/main/README.md#quick-start");
  const article = page.locator("article");
  const block = article.locator("pre").first();
  await expect(block).toContainText("docker run -d --name exactdocs");
  await page.waitForLoadState("networkidle");
  const line = (await block.boundingBox())!;
  await page.mouse.wheel(0, line.y - 420);
  await expect.poll(async () => Math.round((await block.boundingBox())!.y)).toBe(420);
  const { x, y } = (await block.boundingBox())!;
  const { width } = (await article.locator("h2").first().boundingBox())!;
  const area = { x: x - 24, y: y - 170, width: width + 48, height: 560 };
  // Only what is in the picture is checked: the rest of the page has links to other sites.
  const checked = async () =>
    checkText(
      await article.locator(":scope > *").evaluateAll((blocks, { top, bottom }) => {
        const seen = blocks.filter((element) => {
          const box = element.getBoundingClientRect();
          return box.bottom > top && box.top < bottom;
        });
        return seen.map((element) => (element as HTMLElement).innerText).join("\n");
      }, { top: area.y, bottom: area.y + area.height }),
    );
  const components = new Components(page, "github");
  await components.area("readme", area, {}, checked);
  // A triple click selects the line. The block's copy button would copy the `uvx` line as well.
  await page.mouse.click(x + 200, y + 26, { clickCount: 3 });
  const selected = await page.evaluate(() => {
    const range = getSelection()!.getRangeAt(0);
    const { x, y, width, height } = range.getClientRects()[0];
    return { text: range.toString(), box: { x, y, width, height } };
  });
  const recorded = JSON.parse(readFileSync("../videos/public/terminals/docker-run.json", "utf-8"));
  const typed = recorded.slice(0, 5).map(({ text }: { text: string }) => text.replace(/^[$>] +|\\$/g, "").trim());
  expect(selected.text.trim()).toBe(typed.join(" "));
  await page.mouse.move(5, 5);
  await components.area("selected", area, { command: selected.box }, checked);
  await visitor.close();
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
});

test("add-library 1-10: a library and its versions", async ({ page }) => {
  await signIn(page, USER, PASSWORD);
  const take = new Take(page, "add-library");
  const add = page.getByRole("link", { name: "Add library" }).last();
  await add.waitFor();
  await take.scene(1, async () => {
    take.pointerAt(1000, 600);
    await take.zoom(page.getByText("No libraries yet"), add);
    await take.move(add);
    await take.point(add, "right");
  });
  await take.scene(2, async () => {
    await take.click(add);
    await take.zoom();
    const address = page.getByLabel("Repository address");
    await take.type(address, GIT, 0.03);
    const check = page.getByRole("button", { name: "Check repository" });
    await take.click(check);
    const found = page.getByText(/Found on a git server/);
    await take.follow(page.getByRole("combobox", { name: "Version to import" }), 0.4);
    await take.zoom(address, found);
    await take.point(found);
  });
  const version = page.getByRole("combobox", { name: "Version to import" });
  await take.scene(3, async () => {
    await take.choose(version, "tag:v1.4.0");
    await take.zoom(version);
    take.wait(0.8);
    await take.point(version);
  });
  const only = page.getByLabel("Only these paths");
  const without = page.getByLabel("Leave out");
  const preview = page.getByRole("button", { name: "Preview", exact: true });
  await take.scene(4, async () => {
    await take.click(page.locator("summary").first());
    await take.click(preview);
    await take.follow(page.getByRole("region", { name: "Files to import" }), 0.4);
    take.say();
    await expect(without).toHaveValue(/archive/);
    await take.scroll(without);
    await take.zoom(only, without);
    await take.point(without);
  });
  await take.scene(5, async () => {
    const config = page.getByText(/This repository has a context7\.json/);
    await take.zoom();
    await take.scroll(config);
    take.say();
    await take.zoom(config);
    take.wait(0.8);
    await take.point(config);
  });
  await take.scene(6, async () => {
    await take.zoom();
    await take.scroll(without);
    await take.click(without);
    await page.keyboard.press("ControlOrMeta+ArrowDown");
    for (const letter of "\ndocs/legacy/") {
      await page.keyboard.type(letter);
      take.wait(0.06);
      await take.picture();
    }
    await take.click(preview);
    const count = page.getByRole("paragraph").filter({ hasText: /files match/ });
    await take.scroll(count);
    await take.point(count, "right");
  });
  await take.scene(7, async () => {
    await take.click(page.getByRole("button", { name: "Add library", exact: true }));
    take.say();
    const done = page.getByText("11 files imported", { exact: true });
    await take.follow(done, 4);
    await take.point(done);
  });
  await page.goto("/libraries/acme/payments/settings#versions-heading");
  const versions = page.getByRole("region", { name: "Versions" });
  const another = versions.getByRole("button", { name: "Add a version" });
  await another.waitFor();
  take.cut();
  await take.scene(8, async () => {
    take.pointerAt(1100, 640);
    await take.click(another);
    take.say();
    await take.choose(versions.getByRole("combobox", { name: "Version to import" }), "tag:v1.3.0");
    await take.point(versions.getByText(/same paths and tag rules/));
  });
  await take.scene(9, async () => {
    await take.click(versions.getByRole("button", { name: "Add version", exact: true }));
    const added = versions.getByRole("rowheader", { name: /v1\.3\.0/ });
    await take.follow(added, 2.8);
    take.say();
    await take.zoom(versions.getByRole("columnheader", { name: "Version" }), added);
    take.wait(0.8);
    await take.point(added, "left");
  });
  await page.goto("/libraries/acme/payments");
  const change = page.getByRole("button", { name: /Change version/ });
  await change.waitFor();
  take.cut();
  await take.scene(10, async () => {
    take.pointerAt(700, 500);
    await take.click(change);
    take.say();
    const list = page.getByRole("list", { name: "Versions" });
    await take.zoom(list);
    take.wait(0.8);
    await take.point(list, "right");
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
    const command = page.getByText("docker pull acme/payments:1.3");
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
    await take.click(page.getByRole("option", { name: /\/acme\/payments/ }));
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
    await take.point(await session.part(/library ID: \/acme\/payments/), "right");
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
