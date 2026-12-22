// The scenes of the walkthrough videos, in the order of videos/scenes.json, which has their
// callouts and lengths. A test records the scenes in its title; take.ts says how.
import { spawnSync } from "node:child_process";
import { basename, dirname, resolve } from "node:path";
import { expect, type Locator, test } from "@playwright/test";
import { signIn } from "./helpers";
import { env, stableContext } from "./stable";
import { Take } from "./take";
import { Terminal } from "./terminal";

const USER = env("SHOTS_USER");
const PASSWORD = env("SHOTS_PASSWORD");
const GIT = "http://git.example.com/acme/payments.git";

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

test("setup 1-2: docker run", async ({ page }) => {
  const docker = (...args: string[]) => spawnSync("docker", args).status === 0;
  test.skip(!docker("info"), "Docker is not running");
  const image = "ghcr.io/sircypkowskyy/exactdocs:latest";
  if (!docker("pull", "-q", image)) throw new Error(`can't pull ${image}`);
  // The README's command is on screen. What runs is the same image under a name of this run, on a
  // free port of this machine only: `exactdocs` may be someone's server, and this one has no admin.
  const name = basename(dirname(SHOP));
  const run = `docker() { command docker run -d --name ${name} -p 127.0.0.1::3000 -v ${name}:/data ${image}; }`;
  const take = new Take(page, "setup");
  try {
    const terminal = await Terminal.open(take, SHOP, `${run}; export -f docker`);
    await take.scene(1, async () => {
      await terminal.type(
        `docker run -d --name exactdocs -p 3000:3000 -v exactdocs-data:/data ${image}`,
        { key: 0.04 },
      );
      await terminal.enter();
      await take.follow(terminal.line(/^[0-9a-f]{64}/), 0.8);
      await take.point(terminal.line("docker run"));
    });
    await take.scene(2, async () => {
      const volume = await terminal.part("-v exactdocs-data:/data");
      await take.zoom(volume);
      take.wait(0.8);
      await take.point(volume);
    });
  } finally {
    Terminal.closeAll();
    const removed = docker("rm", "-f", name) && docker("volume", "rm", "-f", name);
    expect.soft(removed, `remove the container and the volume ${name} yourself`).toBe(true);
  }
});

test("setup 3-6: the first visit", async ({ page }) => {
  await page.goto("/");
  const take = new Take(page, "setup");
  const name = page.getByLabel("Username");
  const password = page.getByLabel("Password", { exact: true });
  const create = page.getByRole("button", { name: "Create account and sign in" });
  const title = page.getByRole("heading", { name: "Create the admin account" });
  const add = page.getByRole("link", { name: "Add library" }).last();
  await create.waitFor();
  await take.scene(3, async () => {
    take.pointerAt(1100, 640);
    take.wait(0.4);
    await take.zoom(title, create);
    await take.move(name);
    await take.point(title, "right");
  });
  await take.scene(4, async () => {
    await take.type(name, USER);
    await take.type(password, PASSWORD, 0.045);
    await take.type(page.getByLabel("Repeat the password"), PASSWORD, 0.045);
    await take.point(password, "right");
  });
  await take.scene(5, async () => {
    await take.click(create);
    await add.waitFor();
    await take.settle();
    take.say();
    const account = page.getByRole("button", { name: "Account: maya" });
    await take.zoom(account);
    take.wait(0.8);
    await take.point(account);
  });
  await take.scene(6, async () => {
    await take.zoom(page.getByText("No libraries yet"), add);
    await take.move(add);
    await take.point(add);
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
    await take.point(add);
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
    await take.point(added);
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
    await take.point(compare);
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
  await take.scene(1, async () => {
    await terminal.type(
      "uvx exactdocs config --client claude --url http://localhost:3000 --username maya --new-token > .mcp.json",
    );
    await terminal.enter();
    await take.follow(terminal.line("Password:"), 0.6);
    await terminal.type(PASSWORD, { hidden: true });
    take.wait(1);
    await take.zoom(terminal.line("uvx exactdocs"));
    await take.point(terminal.line("uvx exactdocs"));
  });
  await take.scene(2, async () => {
    await terminal.enter();
    await take.follow(terminal.line("created token"), 0.6);
    take.say();
    await take.point(terminal.line("created token"));
  });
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

// Needs Claude Code signed in on this machine, and spends its owner's usage: off unless asked for.
// Uses the .mcp.json that scene 1 wrote.
test("connect-agent 4-10: the agent's session", async ({ page }) => {
  test.skip(!process.env.RECORD_AGENT, "RECORD_AGENT is not set (videos/README.md)");
  const tools = ["resolve-library-id", "query-docs", "read_chunk", "add_docs", "import_status"];
  const allowed = tools.map((tool) => `mcp__exactdocs__${tool}`).join(",");
  const take = new Take(page, "connect-agent");
  const terminal = await Terminal.open(take, SHOP);
  const command = `clear; IS_DEMO=1 claude --no-chrome --verbose --tools "" --setting-sources project --strict-mcp-config --mcp-config .mcp.json --allowedTools ${allowed}`;
  await terminal.type(`${command}\r`, { hidden: true });
  const prompt = terminal.line(/^[>❯]/);
  await prompt.waitFor({ timeout: 60_000 });
  const trust = terminal.line("trust this folder"); // it is new, and holds only our .mcp.json
  if (await trust.isVisible()) {
    await terminal.type("\r", { hidden: true });
    await trust.waitFor({ state: "hidden" });
    await prompt.waitFor();
  }
  const session = page.locator(".xterm-rows > div");
  await take.scene(4, async () => {
    // Below the header, which names the plan and the folder.
    await take.zoom(prompt, session.last());
    await terminal.type(
      "How do I start the Acme Payments sandbox with Docker in v1.3.0, and in v1.4.0? Give the file and commit for each.",
      { key: 0.045 },
    );
    await take.point(prompt);
    await terminal.enter();
  });
  // The question and the tools' results name the versions too. The answer is there when the agent
  // has stopped writing, and has the last line with the image's tag.
  const answer = page.locator("body[data-idle]").locator(terminal.line("acme/payments:1.4"));
  const steps: [number, Locator, number][] = [
    [5, terminal.line("Resolve library ID"), 1.2],
    [6, terminal.line("Query documentation"), 2.3],
    [7, terminal.line("Read one chunk"), 2],
    [8, answer, 2.5],
  ];
  for (const [scene, shown, seconds] of steps) {
    await take.scene(scene, async () => {
      await take.follow(shown, seconds);
      take.say();
      await take.point(shown);
    });
  }
  await take.scene(9, async () => {
    await terminal.type("Add v2.2.0 of /acme/store and tell me when it is imported.");
    await terminal.enter();
    await take.follow(terminal.line("queued"), 2);
    await take.point(terminal.line("queued"));
  });
  await take.scene(10, async () => {
    await take.follow(terminal.line("succeeded"), 3.5);
    take.say();
    await take.point(terminal.line("succeeded"));
  });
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
