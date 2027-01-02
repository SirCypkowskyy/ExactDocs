import AxeBuilder from "@axe-core/playwright";
import { expect, type Page, test } from "@playwright/test";
import { settled, signIn as signInAs } from "./helpers";

const FIXTURE_REPO_URL = process.env.FIXTURE_REPO_URL;
if (!FIXTURE_REPO_URL) throw new Error("FIXTURE_REPO_URL is not set: run the test through e2e/run.py");
// The stand-in GitHub of e2e/run.py: an app created there is installed on acme/docs, not acme/secret.
const GITHUB_URL = process.env.GITHUB_URL;
if (!GITHUB_URL) throw new Error("GITHUB_URL is not set: run the test through e2e/run.py");
const PASSWORD = "a long passphrase here";
const baseURL = process.env.EXACTDOCS_URL;

test("setup, add the fixture repository, browse an article, search a term", async ({ page }) => {
  // setup: a fresh instance sends every visitor to it
  await page.goto("/");
  await expect(page).toHaveURL(/\/setup$/);
  await page.getByLabel("Username").fill("ada");
  await page.getByLabel("Password", { exact: true }).fill(PASSWORD);
  await page.getByLabel("Repeat the password").fill(PASSWORD);
  await page.getByRole("button", { name: "Create account and sign in" }).click();
  await expect(page.getByRole("heading", { name: "Libraries" })).toBeVisible();

  // add the fixture repository over HTTP git
  await page.goto("/libraries/new");
  await page.getByLabel("Repository address").fill(FIXTURE_REPO_URL);
  await page.getByRole("button", { name: "Check repository" }).click();
  await expect(page.getByText("Found on a git server")).toBeVisible();
  await page.getByLabel("Version to import").selectOption({ label: "v1.4.0" });
  await page.getByRole("button", { name: "Add library" }).click();
  await expect(page.getByText(/^\d+ files imported/).first()).toBeVisible({ timeout: 60_000 });
  await page.screenshot({ path: "shots/1-imported.png" });

  // the same repository again: the form says its library ID is taken and links to that library (#219)
  await page.goto("/libraries/new");
  await page.getByLabel("Repository address").fill(FIXTURE_REPO_URL);
  await page.getByRole("button", { name: "Check repository" }).click();
  await expect(
    page.getByText("A library with this repository's ID, /fixture/docs-repo, already exists."),
  ).toBeVisible();
  await page.getByRole("link", { name: "Open /fixture/docs-repo" }).click();
  await expect(page).toHaveURL(/\/libraries\/fixture\/docs-repo$/);
  await expect(
    page.getByRole("navigation", { name: "Breadcrumb" }).getByText("/fixture/docs-repo"),
  ).toBeVisible();
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();

  // browse: the Resilience article renders (markdown, highlighted code, table, callout)
  await page.goto("/libraries/fixture/docs-repo?version=v1.4.0");
  await page.getByRole("treeitem", { name: "docs", exact: true }).click();
  await page.getByRole("treeitem", { name: "guide", exact: true }).click();
  await page.getByRole("treeitem", { name: "Resilience" }).click();
  await expect(page).toHaveURL(/resilience\.md/);
  await expect(page.getByRole("heading", { name: "Resilience" }).first()).toBeVisible();
  await expect(page.locator(".doc-code")).toBeVisible();
  await expect(page.locator(".doc-table table")).toBeVisible();
  await expect(page.locator(".doc-callout")).toBeVisible();
  await page.screenshot({ path: "shots/2-article.png" });

  // search: the result opens its section
  // the header also holds the all-libraries box (#187): use the per-version one
  await page.getByRole("searchbox", { name: "Search v1.4.0" }).fill("retry_policy");
  await page.keyboard.press("Enter");
  const hit = page.locator("[data-result]").first();
  await expect(hit).toContainText("resilience.md");
  await page.screenshot({ path: "shots/3-search.png" });
  await hit.click();
  const section = page.locator("#doc-retry_policy");
  await expect(page).toHaveURL(/#retry_policy$/);
  await expect(section).toBeInViewport();
  await expect(section).toHaveClass(/doc-target/);
  await page.screenshot({ path: "shots/4-section.png" });
});

const signIn = (page: Page) => signInAs(page, "ada", PASSWORD);

// #426: the main pages in both themes, screenshotted, with no axe violation (contrast included).
// Runs after the test above, in the same worker: it reads the library that test imported.
test("the main pages read in the light and the dark theme", async ({ browser }) => {
  const pages = [
    ["libraries", "/"],
    ["article", "/libraries/fixture/docs-repo?version=v1.4.0&path=docs%2Fguide%2Fresilience.md"],
    ["callouts", "/libraries/fixture/docs-repo?version=v1.4.0&path=docs%2Fguide%2Fcallouts.md"],
    ["search", "/libraries/fixture/docs-repo?version=v1.4.0&q=retry_policy"],
    ["settings", "/libraries/fixture/docs-repo/settings"],
    ["sharing", "/libraries/fixture/docs-repo/sharing"],
    ["account", "/account"],
  ] as const;
  for (const colorScheme of ["light", "dark"] as const) {
    // Nothing stored yet: the theme follows the system preference, set before first paint.
    const context = await browser.newContext({ baseURL, colorScheme, reducedMotion: "reduce" });
    const page = await context.newPage();
    await signIn(page);
    expect(await page.locator("html").evaluate((html) => html.classList.contains("dark"))).toBe(
      colorScheme === "dark",
    );
    for (const [name, path] of pages) {
      await page.goto(path);
      await page.waitForLoadState("networkidle");
      await page.screenshot({ path: `shots/theme-${colorScheme}-${name}.png`, fullPage: true });
      await settled(page);
      const { violations } = await new AxeBuilder({ page })
        .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"])
        .analyze();
      expect(
        violations.map(
          (v) => `${name}: ${v.id} ${v.nodes.map((n) => `${n.target} ${n.any[0]?.message}`).join(", ")}`,
        ),
      ).toEqual([]);
    }
    await context.close();
  }

  // The button in the band (#486): Dark sticks across a reload, on a light system, and the button
  // then offers the light theme.
  const context = await browser.newContext({ baseURL, colorScheme: "light" });
  const page = await context.newPage();
  await signIn(page);
  await page.getByRole("button", { name: "Dark theme" }).click();
  await expect(page.locator("html")).toHaveClass(/\bdark\b/);
  await page.reload();
  await expect(page.locator("html")).toHaveClass(/\bdark\b/);
  await expect(page.getByRole("button", { name: "Light theme" })).toBeVisible();
  // Back to following the system: the account keeps a choice, and the tests below set their own.
  const saved = await (await page.request.get("/api/v1/account/preferences")).json();
  const reset = await page.request.put("/api/v1/account/preferences", {
    data: { ...saved.preferences, theme: "system" },
  });
  expect(reset.ok()).toBe(true);
  await context.close();
});

// Layout only a real browser has: long words in a library's title and description (#1087), and the
// longer Polish labels beside the search box (#1088).
test("long words break and the Polish header keeps one row", async ({ page }) => {
  await signIn(page);
  const library = "/api/v1/libraries/fixture/docs-repo";
  const { title, description } = await (await page.request.get(library)).json();
  const saved = await (await page.request.get("/api/v1/account/preferences")).json();
  const long = {
    title: "opentelemetry_instrumentation_fastapi",
    description: `See ${baseURL}/${"a".repeat(80)}`,
  };
  expect((await page.request.patch(library, { data: long })).ok()).toBe(true);
  await page.setViewportSize({ width: 390, height: 844 });
  for (const path of ["", "/settings"]) {
    await page.goto(`/libraries/fixture/docs-repo${path}`);
    await expect(page.getByRole("heading", { level: 1, name: long.title })).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(390);
  }
  await page.request.patch(library, { data: { title, description } });

  await page.request.put("/api/v1/account/preferences", {
    data: { ...saved.preferences, language: "pl" },
  });
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Biblioteki" })).toBeVisible();
  for (const width of [1024, 1280]) {
    await page.setViewportSize({ width, height: 800 });
    expect((await page.locator("header").first().boundingBox())?.height).toBe(56);
  }
  await page.request.put("/api/v1/account/preferences", { data: saved.preferences });
});

const AXE_TAGS = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"];

async function expectNoViolations(page: Page, name: string) {
  await settled(page);
  const { violations } = await new AxeBuilder({ page }).withTags(AXE_TAGS).analyze();
  expect(
    violations.map(
      (v) => `${name}: ${v.id} ${v.nodes.map((n) => `${n.target} ${n.any[0]?.message}`).join(", ")}`,
    ),
  ).toEqual([]);
}

// #427: every page the redesign touched, in both themes and at phone and desktop width, with its
// states that open something (a dialog, results). Runs after the first test: it reads the library
// that test imported.
test("the redesigned pages and their dialogs have no axe violation", async ({ browser }) => {
  test.setTimeout(300_000);
  const pages = [
    ["add-library", "/libraries/new"],
    ["ai", "/ai"],
    ["users", "/users"],
    ["account", "/account"],
    ["global-search", "/search?q=retry_policy"],
    ["global-search-empty", "/search?q=zzzznothingmatches"],
    ["playground", "/playground"],
    ["library", "/libraries/fixture/docs-repo?version=v1.4.0"],
    ["article", "/libraries/fixture/docs-repo?version=v1.4.0&path=docs%2Fguide%2Fresilience.md"],
    ["settings", "/libraries/fixture/docs-repo/settings"],
    ["sharing", "/libraries/fixture/docs-repo/sharing"],
    ["access-log", "/access-log"],
    ["jobs", "/jobs"],
    ["overview", "/overview"],
    ["interface", "/account?tab=interface"],
  ] as const;
  const widths = [
    ["desktop", { width: 1280, height: 900 }],
    ["phone", { width: 390, height: 844 }],
  ] as const;
  for (const colorScheme of ["light", "dark"] as const) {
    for (const [size, viewport] of widths) {
      const context = await browser.newContext({
        baseURL,
        colorScheme,
        viewport,
        reducedMotion: "reduce",
      });
      const page = await context.newPage();
      // The sign-in page is only reachable signed out.
      await page.goto("/sign-in");
      await page.waitForLoadState("networkidle");
      await expectNoViolations(page, `sign-in ${colorScheme} ${size}`);
      await signIn(page);
      for (const [name, path] of pages) {
        await page.goto(path);
        await page.waitForLoadState("networkidle");
        await page.screenshot({
          path: `shots/redesign-${colorScheme}-${size}-${name}.png`,
          fullPage: true,
        });
        await expectNoViolations(page, `${name} ${colorScheme} ${size}`);
        // Nothing pushes the page sideways (#486: the sharing page's actions did at 390 px).
        const overflow = await page.evaluate(
          () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
        );
        expect(overflow, `${name} ${colorScheme} ${size} scrolls sideways`).toBeLessThanOrEqual(0);
      }

      // The playground with results, and the new-token dialog with its secret.
      await page.goto("/playground");
      await page.getByLabel("Query", { exact: true }).fill("retry_policy");
      await page.getByRole("button", { name: "Search" }).click();
      // A fresh instance has no embedding role: hybrid says so, and BM25 still answers.
      await expect(page.getByRole("alert")).toContainText("Unavailable");
      await expectNoViolations(page, `playground error ${colorScheme} ${size}`);
      await page.getByLabel("Mode", { exact: true }).selectOption("bm25");
      await page.getByRole("button", { name: "Search" }).click();
      await expect(page.getByRole("list", { name: /results$/ })).toBeVisible();
      await expectNoViolations(page, `playground results ${colorScheme} ${size}`);

      await page.goto("/account");
      await page.getByRole("button", { name: "New token" }).click();
      await page.getByRole("textbox", { name: "Name" }).fill("axe");
      await expectNoViolations(page, `new-token dialog ${colorScheme} ${size}`);
      await page.getByRole("button", { name: "Create token" }).click();
      await expect(page.getByText("Copy your token now")).toBeVisible();
      await page.screenshot({ path: `shots/redesign-${colorScheme}-${size}-token-secret.png` });
      await expectNoViolations(page, `token secret ${colorScheme} ${size}`);

      // The sharing dialogs (#109): the operator added the library, so it is its creator.
      await page.goto("/libraries/fixture/docs-repo/sharing");
      await page.getByRole("button", { name: "Share", exact: true }).click();
      await expect(page.getByRole("dialog")).toBeVisible();
      await expectNoViolations(page, `share dialog ${colorScheme} ${size}`);
      await page.keyboard.press("Escape");
      await page.getByRole("button", { name: "Transfer ownership" }).click();
      await expect(page.getByRole("dialog")).toBeVisible();
      await expectNoViolations(page, `transfer dialog ${colorScheme} ${size}`);
      await page.keyboard.press("Escape");

      // An open menu hides nothing that stays focusable (#486: menus are not modal).
      await page.goto("/");
      await page.getByRole("button", { name: "More actions for /fixture/docs-repo" }).click();
      await expect(page.getByRole("menu")).toBeVisible();
      await expectNoViolations(page, `row menu ${colorScheme} ${size}`);
      await page.keyboard.press("Escape");
      await context.close();
    }
  }
});

// #427 round-2 leftovers, kept from coming back: the reader's type sizes, the pills in search
// results, and how much of a phone screen the library page spends on controls.
test("the reader, the search pills and the phone library page keep their proportions", async ({
  browser,
}) => {
  const context = await browser.newContext({
    baseURL,
    viewport: { width: 390, height: 844 },
    reducedMotion: "reduce",
  });
  const page = await context.newPage();
  await signIn(page);

  // Reader: no text below 12 px and a short list of sizes (the scale in web/DESIGN.md).
  await page.goto("/libraries/fixture/docs-repo?version=v1.4.0&path=docs%2Fguide%2Fresilience.md");
  await expect(page.locator(".doc-code")).toBeVisible();
  const sizes = await page.locator("main").evaluate((main) => {
    const found = new Map<number, string>();
    const walker = document.createTreeWalker(main, NodeFilter.SHOW_TEXT);
    for (let n = walker.nextNode(); n; n = walker.nextNode()) {
      const el = n.parentElement;
      if (!el || !n.textContent?.trim() || el.closest(".sr-only")) continue;
      const size = Math.round(Number.parseFloat(getComputedStyle(el).fontSize));
      if (!found.has(size)) found.set(size, `${el.tagName.toLowerCase()}.${el.className}`);
    }
    return [...found].sort((a, b) => a[0] - b[0]);
  });
  console.log(`reader font sizes at 390: ${sizes.map(([s, e]) => `${s} (${e})`).join("; ")}`);
  expect(Math.min(...sizes.map(([size]) => size))).toBeGreaterThanOrEqual(12);
  expect(sizes.length).toBeLessThanOrEqual(8);

  // Search pills: 12 px text in a 20 px pill, not the size of the line they sit under.
  await page.goto("/libraries/fixture/docs-repo?version=v1.4.0&q=retry_policy");
  const pill = page.locator('ul[aria-label="Tags"] li').first();
  await expect(pill).toBeVisible();
  const box = await pill.boundingBox();
  expect(box?.height).toBeLessThanOrEqual(24);
  expect(await pill.evaluate((el) => getComputedStyle(el).fontSize)).toBe("12px");

  // Library page: the controls (picker, files, search, tags) end before the first file row.
  await page.goto("/libraries/fixture/docs-repo?version=v1.4.0");
  const tree = page.getByRole("treeitem").first();
  await expect(tree).toBeVisible();
  const band = await page.locator("header").first().boundingBox();
  const first = await tree.boundingBox();
  const stack = (first?.y ?? 0) - ((band?.y ?? 0) + (band?.height ?? 0));
  console.log(`library page at 390: ${Math.round(stack)} px from the band to the first file`);
  expect(stack).toBeLessThanOrEqual(380);
  await context.close();
});

// A library row opens its library from anywhere on it, through the title link stretched over it;
// the row's kebab keeps its own click. Pressed controls shrink a touch, except under reduced motion.
test("a library row opens from anywhere on it, and presses follow reduced motion", async ({
  browser,
}) => {
  for (const viewport of [
    { width: 1280, height: 800 },
    { width: 390, height: 844 },
  ]) {
    const context = await browser.newContext({ baseURL, viewport });
    const page = await context.newPage();
    await signIn(page);
    const link = page.locator('a[href="/libraries/fixture/docs-repo"]').first();
    await expect(link).toBeVisible();
    const row = link.locator("xpath=ancestor::*[@data-row-link][1]");
    // Clicked once the sign-in's view transition is over (#712): while it runs, <html> takes the
    // pointer, Playwright retries the click with other scroll alignments, and at 390 px the page
    // is 10 px taller than the viewport, so it scrolls.
    await expect(page.getByText(/^1 library/)).toBeVisible();
    await settled(page);

    // The kebab is above the stretched link: it opens its menu and the page stays.
    await row.getByRole("button", { name: /More actions/ }).click();
    await expect(page.getByRole("menuitem").first()).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(page.getByRole("menu")).toBeHidden();
    await expect(page).toHaveURL(/\/$/);

    // A spot of the row's background, away from the title: the browser hits the link there.
    // Measured where it is probed, after the clicks above, so no scroll falls in between.
    const { hit, ...spot } = await row.evaluate((el) => {
      const box = el.getBoundingClientRect();
      const x = box.x + box.width * 0.6;
      const y = box.y + box.height - 4;
      return { x, y, hit: document.elementFromPoint(x, y)?.closest("a")?.getAttribute("href") };
    });
    expect(hit).toBe("/libraries/fixture/docs-repo");
    await page.mouse.click(spot.x, spot.y);
    await expect(page).toHaveURL(/\/libraries\/fixture\/docs-repo$/);
    await context.close();
  }

  for (const reducedMotion of ["no-preference", "reduce"] as const) {
    const context = await browser.newContext({ baseURL, reducedMotion });
    const page = await context.newPage();
    await signIn(page);
    const button = page.getByRole("link", { name: "Add library" }).first();
    // Measured once the list and its count are in, so the header no longer moves.
    await expect(page.locator('a[href="/libraries/fixture/docs-repo"]').first()).toBeVisible();
    await expect(page.getByText(/^1 library/)).toBeVisible();
    await settled(page);
    const box = await button.boundingBox();
    if (!box) throw new Error("no button");
    await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2);
    await page.mouse.down();
    // The press transition takes 120 ms; read the scale it lands on.
    await page.waitForTimeout(300);
    const [scale, reduced] = await button.evaluate((el) => [
      getComputedStyle(el).scale,
      document.documentElement.hasAttribute("data-reduce-motion"),
    ]);
    await page.mouse.up();
    expect(reduced, reducedMotion).toBe(reducedMotion === "reduce");
    expect(scale, reducedMotion).toBe(reducedMotion === "reduce" ? "none" : "0.97");
    await context.close();
  }
});

// #427, "lists stay responsive with large libraries": the real UI build in a real browser, with the
// two lists that grow answered from synthetic data (300 libraries in pages of 50; a version of 7,000 articles that
// pages 100 at a time). It records load time, long tasks (> 50 ms) and frame times while scrolling,
// prints them, and fails only on budgets loose enough for a CI machine without a GPU.
async function observeLongTasks(page: Page) {
  await page.addInitScript(() => {
    const w = window as unknown as { __long: number[] };
    w.__long = [];
    new PerformanceObserver((list) => {
      for (const e of list.getEntries()) w.__long.push(e.duration);
    }).observe({ type: "longtask", buffered: true });
  });
}

const longest = (page: Page) =>
  page.evaluate(() => Math.max(0, ...(window as unknown as { __long: number[] }).__long));

/** Scrolls `selector` (or the page) one step per frame for `ms`; returns the frame times. */
function scrollFrames(page: Page, selector: string | null, ms: number) {
  return page.evaluate(
    ([sel, duration]) =>
      new Promise<{ frames: number; p95: number; max: number }>((resolve) => {
        const el = sel ? document.querySelector(sel) : document.scrollingElement;
        const deltas: number[] = [];
        let last = performance.now();
        const start = last;
        let down = true;
        const tick = (now: number) => {
          deltas.push(now - last);
          last = now;
          if (el) {
            el.scrollTop += down ? 48 : -48;
            if (el.scrollTop + el.clientHeight >= el.scrollHeight - 1 || el.scrollTop <= 0) {
              down = !down;
            }
          }
          if (now - start < Number(duration)) requestAnimationFrame(tick);
          else {
            const sorted = [...deltas].sort((a, b) => a - b);
            resolve({
              frames: deltas.length,
              p95: sorted[Math.floor(sorted.length * 0.95)] ?? 0,
              max: sorted.at(-1) ?? 0,
            });
          }
        };
        requestAnimationFrame(tick);
      }),
    [selector, ms] as const,
  );
}

test("the library list and the file tree stay responsive with large libraries", async ({
  browser,
}) => {
  test.setTimeout(180_000);
  const context = await browser.newContext({
    baseURL,
    viewport: { width: 1280, height: 900 },
    reducedMotion: "reduce",
  });
  const page = await context.newPage();
  await observeLongTasks(page);
  await signIn(page);

  // 300 libraries: the real first one, copied.
  const real = await (await page.request.get("/api/v1/libraries")).json();
  const base = real.libraries[0];
  const bulk = Array.from({ length: 300 }, (_, i) => ({
    ...base,
    id: `/bulk/lib-${i}`,
    title: `Library ${i}`,
  }));
  // The list is numbered pages (#486), each one request by offset (or after a cursor).
  await page.route(/\/api\/v1\/libraries\?/, (route) => {
    const q = new URL(route.request().url()).searchParams;
    const from = Number(q.get("offset") ?? q.get("cursor") ?? 0);
    const limit = Number(q.get("limit") ?? 20);
    return route.fulfill({
      json: {
        ...real,
        libraries: bulk.slice(from, from + limit),
        total: bulk.length,
        next_cursor: from + limit < bulk.length ? String(from + limit) : null,
      },
    });
  });
  const started = Date.now();
  await page.goto("/");
  // The first page is 20 libraries of 300, and says so; any other page is one request away.
  const pagination = page.getByRole("navigation", { name: "Pagination" });
  await expect(pagination.getByText("1–20 of 300")).toBeVisible();
  await expect(page.getByRole("link", { name: "Library 19", exact: true })).toBeVisible();
  await expect(page.getByRole("link", { name: "Library 299", exact: true })).toHaveCount(0);
  const firstMs = Date.now() - started;
  // The largest page, the next one, then straight to the last one.
  await pagination.getByLabel("Rows per page").selectOption("100");
  await expect(pagination.getByText("1–100 of 300")).toBeVisible();
  await pagination.getByRole("button", { name: "Next page" }).click();
  await expect(pagination.getByText("101–200 of 300")).toBeVisible();
  await pagination.getByRole("button", { name: "Last page" }).click();
  await expect(pagination.getByText("201–300 of 300")).toBeVisible();
  await expect(page.getByRole("link", { name: "Library 299", exact: true })).toBeVisible();
  await expect(pagination.getByRole("button", { name: "Next page" })).toHaveAttribute(
    "aria-disabled",
    "true",
  );
  const listMs = Date.now() - started;
  const nodes = await page.evaluate(() => document.querySelectorAll("*").length);
  const list = await scrollFrames(page, null, 1500);
  console.log(
    `300 libraries in pages of 20 and 100: first page in ${firstMs} ms, last page in ${listMs} ms, ${nodes} DOM nodes, longest task ${Math.round(await longest(page))} ms, scroll frames p95 ${Math.round(list.p95)} ms max ${Math.round(list.max)} ms`,
  );
  expect(firstMs).toBeLessThan(4000);
  expect(listMs).toBeLessThan(8000);
  expect(await longest(page)).toBeLessThan(1000);
  // As the file tree below: GitHub-hosted runners (#468) measured 33 and 50 ms here (2 and 3
  // frames at 60 Hz); 100 ms is under 6 frames.
  expect(list.p95).toBeLessThan(100);
  await page.unroute(/\/api\/v1\/libraries\?/);

  // One version of 7,000 articles, paged 100 at a time like the API does.
  // One flat folder is the worst case for the DOM: every file is a row.
  const all = Array.from({ length: 7000 }, (_, i) => `page-${String(i).padStart(4, "0")}.md`);
  await page.route(/\/api\/v1\/libraries\/fixture\/docs-repo\/articles\?/, (route) => {
    const q = new URL(route.request().url()).searchParams;
    const prefix = q.get("path_prefix") ?? "";
    const from = Number(q.get("cursor") ?? 0);
    const limit = Number(q.get("limit") ?? 100);
    const matching = all.filter((p) => p.startsWith(prefix));
    const slice = matching.slice(from, from + limit);
    return route.fulfill({
      json: {
        articles: slice.map((path) => ({ path, title: "", tags: [], size: 100 })),
        next_cursor: from + limit < matching.length ? String(from + limit) : null,
      },
    });
  });
  await page.goto("/libraries/fixture/docs-repo?version=v1.4.0");
  const more = page.getByRole("treeitem", { name: /Show more/ });
  const treeStart = Date.now();
  for (let i = 0; i < 20; i++) {
    const before = await page.getByRole("treeitem").count();
    await more.click();
    await expect.poll(() => page.getByRole("treeitem").count()).toBeGreaterThan(before);
  }
  const pagingMs = Date.now() - treeStart;
  const rows = await page.getByRole("treeitem").count();
  const tree = await scrollFrames(page, "#file-tree > div:last-child", 1500);
  console.log(
    `file tree after 20 pages: ${rows} rows, ${pagingMs} ms to click through, longest task ${Math.round(await longest(page))} ms, scroll frames p95 ${Math.round(tree.p95)} ms max ${Math.round(tree.max)} ms`,
  );
  expect(rows).toBeGreaterThan(1500);
  expect(await longest(page)).toBeLessThan(1000);
  // GitHub-hosted runners (#468: 2 vCPU, no GPU) measured 50 and 67 ms here (3 and 4 frames at
  // 60 Hz) where the old self-hosted VM stayed under 50; 100 ms is under 6 frames.
  expect(tree.p95).toBeLessThan(100);
  await context.close();
});

/**
 * Elements whose content runs out of their box (#576): a child or a line of text reaches past an
 * edge of an element that neither scrolls nor ends in an ellipsis that a title spells out in full.
 * Children placed on purpose (absolute, fixed), a child's negative margin (a bleed), hanging spaces
 * in pre-wrapped text and pseudo-elements (a larger hit area) don't count. Only the innermost
 * culprits: a parent that overflows because its child does is the same problem.
 */
const overflowing = (page: Page) =>
  page.evaluate(() => {
    const flagged: [HTMLElement, string][] = [];
    const placed = (el: Element) => /absolute|fixed/.test(getComputedStyle(el).position);
    const range = document.createRange();
    /** A child's box with its negative margins added back: a bleed is meant. */
    const marginBox = (child: Element) => {
      const r = child.getBoundingClientRect();
      const m = getComputedStyle(child);
      const out = (v: string) => Math.min(0, Number.parseFloat(v));
      return {
        left: r.left - out(m.marginLeft),
        right: r.right + out(m.marginRight),
        bottom: r.bottom + out(m.marginBottom),
        width: r.width,
        height: r.height,
      };
    };
    for (const el of document.body.querySelectorAll<HTMLElement>("*")) {
      if (!(el instanceof HTMLElement) || el.closest(".sr-only, [aria-hidden=true], svg")) continue;
      if (el.matches("input, textarea, select, iframe, canvas, img, video")) continue;
      const box = el.getBoundingClientRect();
      if (box.width < 2 || box.height < 2 || !el.checkVisibility({ visibilityProperty: true })) {
        continue;
      }
      const style = getComputedStyle(el);
      // An inline element has no box of its own for text to run out of: its lines wrap in the parent.
      if (style.display === "inline" || style.display === "contents") continue;
      const scrolls = (v: string) => v === "auto" || v === "scroll";
      // An ellipsis is fine when the full text is one hover away.
      const ellipsis = style.textOverflow === "ellipsis" && !!el.closest("[title]");
      const left = box.left + el.clientLeft;
      const right = left + el.clientWidth;
      const bottom = box.top + el.clientTop + el.clientHeight;
      let wide = 0;
      let tall = 0;
      // Spaces at the end of a pre-wrapped line hang past the edge by design.
      const hanging = style.whiteSpace.startsWith("pre-wrap");
      for (const child of el.childNodes) {
        const rects: { left: number; right: number; bottom: number; width: number; height: number }[] = [];
        if (child instanceof Element) {
          if (placed(child) || child.closest(".sr-only") || !child.checkVisibility()) continue;
          if (hanging && getComputedStyle(child).display === "inline") continue;
          rects.push(marginBox(child));
        } else if (child.nodeType === Node.TEXT_NODE && child.textContent?.trim() && !hanging) {
          range.selectNodeContents(child);
          rects.push(...range.getClientRects());
        }
        for (const r of rects) {
          if (r.width === 0 && r.height === 0) continue;
          wide = Math.max(wide, r.right - right, left - r.left);
          tall = Math.max(tall, r.bottom - bottom);
        }
      }
      const isWide = !scrolls(style.overflowX) && !ellipsis && wide > 1;
      const isTall = !scrolls(style.overflowY) && tall > 2;
      if (!isWide && !isTall) continue;
      const name = `${el.tagName.toLowerCase()}.${String(el.className).split(" ").slice(0, 5).join(".")}`;
      const how = `${isWide ? ` ${Math.round(wide)} px wide` : ""}${isTall ? ` ${Math.round(tall)} px tall` : ""}`;
      flagged.push([el, `${name} "${el.textContent?.trim().slice(0, 40)}"${how}`]);
    }
    return flagged
      .filter(([el]) => !flagged.some(([other]) => other !== el && el.contains(other)))
      .map(([, text]) => text);
  });

// #576: at the two largest text sizes the main pages reflow: nothing runs out of its box, nothing
// scrolls the page sideways, and axe still passes. Runs after the first test: it reads the library
// that test imported.
test("the main pages reflow at the two largest text sizes", async ({ browser }) => {
  test.setTimeout(400_000);
  const pages = [
    ["libraries", "/"],
    ["overview", "/overview"],
    ["library", "/libraries/fixture/docs-repo?version=v1.4.0"],
    ["article", "/libraries/fixture/docs-repo?version=v1.4.0&path=docs%2Fguide%2Fresilience.md"],
    ["search", "/libraries/fixture/docs-repo?version=v1.4.0&q=retry_policy"],
    ["global-search", "/search?q=retry_policy"],
    ["settings", "/libraries/fixture/docs-repo/settings"],
    ["sharing", "/libraries/fixture/docs-repo/sharing"],
    ["add-library", "/libraries/new"],
    ["playground", "/playground"],
    ["jobs", "/jobs"],
    ["users", "/users"],
    ["access-log", "/access-log"],
    ["ai", "/ai"],
    ["account", "/account"],
    ["account-sign-in", "/account?tab=sign-in"],
    ["interface", "/account?tab=interface"],
  ] as const;
  const widths = [
    ["desktop", { width: 1280, height: 900 }],
    ["phone", { width: 375, height: 812 }],
  ] as const;
  const problems: string[] = [];
  for (const scale of [125, 150]) {
    for (const [size, viewport] of widths) {
      const context = await browser.newContext({ baseURL, viewport, reducedMotion: "reduce" });
      const page = await context.newPage();
      await signIn(page);
      const saved = await (await page.request.get("/api/v1/account/preferences")).json();
      const setScale = async (text_scale: number) => {
        const response = await page.request.put("/api/v1/account/preferences", {
          data: { ...saved.preferences, text_scale },
        });
        expect(response.ok()).toBe(true);
      };
      await setScale(scale);
      const check = async (label: string) => {
        await settled(page);
        problems.push(...(await overflowing(page)).map((p) => `${label}: ${p}`));
        const sideways = await page.evaluate(
          () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
        );
        if (sideways > 0) problems.push(`${label}: the page scrolls sideways by ${sideways} px`);
        await expectNoViolations(page, label);
      };
      for (const [name, path] of pages) {
        await page.goto(path);
        await page.waitForLoadState("networkidle");
        await expect(page.locator("html")).toHaveCSS("font-size", `${(16 * scale) / 100}px`);
        await page.screenshot({ path: `shots/text-${scale}-${size}-${name}.png`, fullPage: true });
        await check(`${name} ${scale}% ${size}`);
      }
      await page.goto("/account");
      await page.getByRole("button", { name: "New token" }).click();
      await expect(page.getByRole("dialog")).toBeVisible();
      await check(`new-token dialog ${scale}% ${size}`);
      await setScale(100);
      await context.close();
    }
  }
  expect(problems).toEqual([]);
});

// A page's Help tour: it opens from the header, rings each part on a dimmed page, steps by
// keyboard, leaves with Escape back on the Help button, and reads cleanly in both themes and on a
// phone. Runs after the first test: the libraries page lists the library it imported.
test("the libraries page's Help tour walks the page by keyboard", async ({ browser }) => {
  for (const colorScheme of ["light", "dark"] as const) {
    for (const [size, viewport] of [
      ["desktop", { width: 1280, height: 800 }],
      ["phone", { width: 375, height: 812 }],
    ] as const) {
      const context = await browser.newContext({ baseURL, colorScheme, viewport });
      const page = await context.newPage();
      await signIn(page);
      const help = page.getByRole("main").getByRole("button", { name: "Help" });
      await help.click();
      const tour = page.getByRole("dialog", { name: "Using the library list" });
      await expect(tour.getByRole("button", { name: "Next" })).toBeFocused();
      await expect(tour.getByText("1 of 4", { exact: true })).toBeVisible();
      const ring = page.locator('[data-slot="tour-spotlight"]');
      await expect(ring).toBeVisible();
      await settled(page);
      await page.screenshot({ path: `shots/tour-${colorScheme}-${size}-1.png` });
      await expectNoViolations(page, `tour ${colorScheme} ${size}`);

      await page.keyboard.press("ArrowRight");
      await expect(tour.getByText("2 of 4", { exact: true })).toBeVisible();
      await page.keyboard.press("Enter");
      await page.keyboard.press("Enter");
      await expect(tour.getByText("Add a library")).toBeVisible();
      // The ringed part is scrolled into view.
      await expect(page.locator('[data-tour="add-library"]').first()).toBeInViewport();
      await settled(page);
      await page.screenshot({ path: `shots/tour-${colorScheme}-${size}-4.png` });
      const sideways = await page.evaluate(
        () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
      );
      expect(sideways, `tour ${colorScheme} ${size} scrolls sideways`).toBeLessThanOrEqual(0);

      await page.keyboard.press("Escape");
      await expect(tour).toBeHidden();
      await expect(ring).toHaveCount(0);
      await expect(help).toBeFocused();
      await context.close();
    }
  }
});

// A private repository without a token: the server reads it as its GitHub App, from the stand-in
// GitHub. Last, because the tests above count one library.
test("an admin creates a GitHub App and adds a private repository with it", async ({ page }) => {
  await signIn(page);

  // An answer from GitHub that nobody asked for connects nothing, and leaves the address.
  await page.goto("/github-app?code=planted&state=guessed");
  await expect(page.getByText(/Nothing was connected/)).toBeVisible();
  await expect(page).toHaveURL(/\/github-app$/);
  await expect(page.getByRole("heading", { name: "Create an app on GitHub" })).toBeVisible();
  await expectNoViolations(page, "no GitHub App");
  await page.screenshot({ path: "shots/app-create.png", fullPage: true });

  // Created on GitHub with one click there: nothing is pasted, and the server is not restarted.
  const create = page.getByRole("region", { name: "Create an app on GitHub" });
  await create.getByLabel("GitHub address").fill(GITHUB_URL);
  await create.getByRole("button", { name: "Continue on GitHub" }).click();
  await expect(page).toHaveURL((url) => url.href.startsWith(`${GITHUB_URL}/settings/apps/new?`));
  await page.getByRole("button", { name: "Create GitHub App" }).click();
  await expect(page.getByRole("link", { name: /^Docs reader/ })).toBeVisible();
  await expect(page).toHaveURL(/\/github-app$/);
  await expectNoViolations(page, "the connected app");
  await page.screenshot({ path: "shots/app-connected.png", fullPage: true });
  await page.getByRole("button", { name: "Remove Docs reader" }).click();
  await page.getByRole("alertdialog").getByRole("button", { name: "Remove app" }).click();
  await page.getByRole("alertdialog").getByRole("button", { name: "Close" }).click();
  await expect(create).toBeVisible();

  // The same from the add form: the app and a token side by side, and back with the address kept.
  // The form creates apps on github.com; only here the request names the stand-in instead.
  await page.route("**/api/v1/github-apps/setups", (route) =>
    route.continue({ postData: { ...route.request().postDataJSON(), base_url: GITHUB_URL } }),
  );
  const needsOne = {
    installed: false,
    app: null,
    page: null,
    lost: null,
    lost_because: null,
    organization: true,
  };
  const installation = "**/api/v1/github-apps/installation";
  await page.route(installation, (route) => route.fulfill({ json: needsOne }));
  await page.goto("/libraries/new");
  const app = page.getByRole("radio", { name: "GitHub App" });
  const form = page.locator("form").filter({ has: page.getByLabel("Repository address") });
  const check = page.getByRole("button", { name: "Check repository" });
  await page.getByLabel("Repository address").fill("https://github.com/acme/docs");
  await page.getByLabel("This repository is private").check();
  // No app is connected: a token is the way until the app is chosen.
  await expect(page.getByRole("radio", { name: "Access token" })).toBeChecked();
  await app.check();
  await expect(page.getByLabel("Account or organization (optional)")).toHaveValue("acme");
  await expectNoViolations(page, "connecting an app in the add form");
  await form.screenshot({ path: "shots/app-add-connect.png" });
  await page.getByRole("button", { name: "Continue on GitHub" }).click();
  await page.getByRole("button", { name: "Create GitHub App" }).click();
  await expect(page).toHaveURL(/\/libraries\/new$/);
  await expect(page.getByLabel("Repository address")).toHaveValue("https://github.com/acme/docs");
  await expect(page.getByText("GitHub App connected")).toBeVisible();

  // Deleted on GitHub meanwhile: the first step is to do again, right here. Only GitHub's answer is
  // played; the stand-in's own app stays.
  await page.unroute("**/api/v1/github-apps/setups");
  await page.unroute(installation);
  await page.route(installation, (route) =>
    route.fulfill({ json: { ...needsOne, lost: "Docs reader", lost_because: "deleted" } }),
  );
  await page.reload();
  await page.getByLabel("Repository address").fill(`${GITHUB_URL}/acme/docs`);
  await page.getByLabel("This repository is private").check();
  await expect(page.getByText(/Docs reader was deleted on GitHub/)).toBeVisible();
  await expect(page.getByRole("button", { name: "Continue on GitHub" })).toBeVisible();
  await expectNoViolations(page, "the app deleted on GitHub");
  await form.screenshot({ path: "shots/app-add-gone.png" });
  await page.unroute(installation);
  await page.reload();
  await page.getByLabel("This repository is private").check();

  // Another organization's repository needs an app of its own: connected here, beside the first.
  await page.getByLabel("Repository address").fill(`${GITHUB_URL}/umbrella/handbook`);
  await expect(page.getByText("Repositories of umbrella need an app of their own.")).toBeVisible();
  await expect(page.getByLabel("Account or organization (optional)")).toHaveValue("umbrella");
  await expectNoViolations(page, "an app for another organization");
  await form.screenshot({ path: "shots/app-add-another.png" });
  await page.getByRole("button", { name: "Continue on GitHub" }).click();
  // Coming back, the form asks about the repository while the app is still being connected. That
  // answer is out of date, and here it even comes last: the form must not offer to connect again.
  const finish = "**/api/v1/github-apps/setups/finish";
  let early = () => {};
  const askedEarly = new Promise<void>((resolve) => {
    early = resolve;
  });
  const connected = page.waitForResponse(finish);
  await page.route(finish, async (route) => {
    await askedEarly;
    await route.continue();
  });
  await page.route(
    installation,
    async (route) => {
      const response = await route.fetch();
      early();
      await connected;
      await route.fulfill({ response }).catch(() => {}); // the page may have given it up
    },
    { times: 1 },
  );
  await page.getByRole("button", { name: "Create GitHub App" }).click();
  await expect(page).toHaveURL(/\/libraries\/new$/);
  await expect(page.getByText("umbrella reader")).toBeVisible();
  await expect(page.getByRole("link", { name: /Install on GitHub/ })).toHaveAttribute(
    "href",
    `${GITHUB_URL}/apps/umbrella-reader/installations/new`,
  );
  await expect(page.getByRole("button", { name: "Continue on GitHub" })).toHaveCount(0);
  await page.unroute(finish);

  // Not installed there: the form says so, links to the app's page and still takes a token.
  await page.getByLabel("Repository address").fill(`${GITHUB_URL}/acme/secret`);
  await expect(page.getByLabel("This repository is private")).toBeChecked();
  await expect(app).toBeChecked();
  await expect(page.getByRole("link", { name: /Install on GitHub/ })).toBeVisible();
  await expectNoViolations(page, "the steps to a repository read with the app");
  await form.screenshot({ path: "shots/app-add-ready.png" });
  await expect(page.locator("input[type=password]")).toHaveCount(0);
  await check.click();
  await expect(page.getByText(/The GitHub App has no access to this repository/)).toBeVisible();
  await expect(app).toBeFocused();
  await expect(page.getByRole("link", { name: /Install on GitHub/ })).toHaveAttribute(
    "href",
    `${GITHUB_URL}/apps/docs-reader/installations/new`,
  );
  await page.screenshot({ path: "shots/app-no-access.png", fullPage: true });
  await expectNoViolations(page, "the app without access");
  await page.getByRole("radio", { name: "Access token" }).check();
  await expect(page.locator("input[type=password]")).toBeVisible();
  await expectNoViolations(page, "a token instead of the app");

  // Installed: checked, previewed and imported, with nothing to paste.
  // This one is searched for in the list of what the apps read, a shortcut beside the address.
  await page.setViewportSize({ width: 1280, height: 900 });
  const pick = page.getByRole("button", { name: "Or pick one that your GitHub App reads" });
  await expectNoViolations(page, "the way to the list of repositories");
  // The other app reads nothing on the stand-in; here it has a library and a public repository.
  const of = (name: string, more: object) => ({
    name: `umbrella/${name}`,
    url: `${GITHUB_URL}/umbrella/${name}`,
    private: true,
    library: null,
    ...more,
  });
  await page.route("**/github-apps/Iv23liumbrella/repositories", async (route) => {
    const umbrella = {
      account: "umbrella",
      page: GITHUB_URL,
      every_repository: true,
      suspended: false,
      total: 2,
      repositories: [of("api", { library: "/umbrella/api" }), of("handbook", { private: false })],
    };
    await route.fulfill({ json: { install_page: GITHUB_URL, installations: [umbrella] } });
  });
  await pick.click();
  await expect(page.getByRole("group", { name: "umbrella Organization" })).toBeVisible();
  const found = page.getByRole("option", { name: "docs Private" });
  await expect(found).toBeVisible();
  await expect(page.getByRole("option", { name: /secret/ })).toHaveCount(0);
  await expectNoViolations(page, "the repositories the apps read");
  await page.screenshot({ path: "shots/app-pick.png" });
  await page.getByRole("combobox", { name: "Repositories your GitHub Apps read" }).fill("doc");
  await page.keyboard.press("Enter");
  await expect(page.getByLabel("Repository address")).toHaveValue(`${GITHUB_URL}/acme/docs`);
  await page.unroute("**/github-apps/Iv23liumbrella/repositories");
  await expect(page.getByLabel("Repository address")).toBeFocused();
  await expect(app).toBeChecked();
  await expect(page.getByText("Installed on this repository.")).toBeVisible();
  await check.click();
  await expect(page.getByLabel("Library ID")).toHaveValue("/acme/docs");
  await expect(page.getByText("ExactDocs can read it.")).toBeVisible();
  for (const [name, colorScheme, width] of [
    ["dark", "dark", 1280],
    ["phone", "light", 390],
  ] as const) {
    await page.emulateMedia({ colorScheme });
    await page.setViewportSize({ width, height: 900 });
    // The theme's own transitions start with the next frame, and one may be cut short by the resize:
    // ask whether anything still moves instead of waiting for each to end.
    await expect
      .poll(() =>
        page.evaluate(async () => {
          await new Promise((next) => requestAnimationFrame(() => requestAnimationFrame(next)));
          return document.getAnimations().filter((a) => a.playState === "running").length;
        }),
      )
      .toBe(0);
    await expectNoViolations(page, `the steps done, ${name}`);
    await form.screenshot({ path: `shots/app-add-done-${name}.png` });
  }
  await page.setViewportSize({ width: 1280, height: 420 });
  await page.getByLabel("Version to import").selectOption({ label: "v1.4.0" });
  await page.getByRole("button", { name: "Preview", exact: true }).click();
  await expect(page.getByText(/^\d+ files match\.$/).first()).toBeVisible();
  await page.getByRole("button", { name: "Add library" }).click();
  await expect(page.getByText(/^\d+ files imported/).first()).toBeVisible({ timeout: 60_000 });

  // The settings say what reads it, and no secret.
  await page.goto("/libraries/acme/docs/settings");
  const access = page.getByRole("region", { name: "Repository access" });
  await expect(access.getByText(/^Read with the GitHub App/)).toBeVisible();
  await access.screenshot({ path: "shots/app-settings.png" });
  await expectNoViolations(page, "the settings of a library read with the app");

  // Removing the app says first what stops; the imported version stays.
  await page.goto("/github-app");
  await expect(page.getByRole("link", { name: /^umbrella reader/ })).toBeVisible();
  // Each app lists what it reads there: a library already, or one to be added from here.
  await expect(page.getByRole("link", { name: "Open library acme/docs" })).toBeVisible();
  await expect(page.getByText("Not installed yet")).toBeVisible();
  await expect(page.getByRole("link", { name: /Add or remove on GitHub/ })).toHaveAttribute(
    "href",
    `${GITHUB_URL}/organizations/acme/settings/installations/7`,
  );
  await page.setViewportSize({ width: 1280, height: 900 });
  await page.screenshot({ path: "shots/app-list.png", fullPage: true });
  await page.setViewportSize({ width: 390, height: 900 });
  await expectNoViolations(page, "two connected apps on a phone");
  await page.screenshot({ path: "shots/app-list-phone.png", fullPage: true });
  await page.setViewportSize({ width: 1280, height: 420 });
  await expectNoViolations(page, "two connected apps");
  await page.getByRole("button", { name: "Remove Docs reader" }).click();
  const dialog = page.getByRole("alertdialog");
  await expect(dialog.getByText(/^1 library is read with it\. It stops syncing/)).toBeVisible();
  await expectNoViolations(page, "removing the app");
  await dialog.getByRole("button", { name: "Remove app" }).click();
  await expect(dialog.getByText("Delete Docs reader on GitHub too?")).toBeVisible();
  await expect(page.getByText("1 library", { exact: true })).toHaveCount(0); // not umbrella's
  await expectNoViolations(page, "an app removed here and still on GitHub");
  await page.screenshot({ path: "shots/app-removed.png" });
  const opened = page.waitForEvent("popup");
  await dialog.getByRole("link", { name: /^Delete on GitHub/ }).click();
  await expect(await opened).toHaveURL(
    `${GITHUB_URL}/organizations/acme/settings/apps/docs-reader/advanced`,
  );
  await expect(dialog).toHaveCount(0);
  await expect(page.getByRole("heading", { level: 1 })).toBeFocused();
  await expect(page.getByRole("link", { name: /^Docs reader/ })).toHaveCount(0);
  await expect(page.getByRole("link", { name: /^umbrella reader/ })).toBeVisible();
  // The list no longer calls the library synced, and its settings lead to a new app.
  await page.setViewportSize({ width: 1280, height: 900 });
  await page.getByRole("link", { name: "Libraries", exact: true }).first().click();
  await page.getByRole("button", { name: "No access" }).click();
  await expect(page.getByText(/is not connected any more/)).toBeVisible();
  await expectNoViolations(page, "a library nothing reads any more");
  await page.screenshot({ path: "shots/app-no-access-list.png" });
  await page.getByRole("link", { name: "Open its repository access" }).click();
  await expect(access.getByRole("button", { name: "Continue on GitHub" })).toBeVisible();
  await expect(access.getByLabel("Account or organization (optional)")).toHaveValue("acme");
  await expectNoViolations(page, "the settings of a library nothing reads any more");
  await access.screenshot({ path: "shots/app-settings-gone.png" });
  // A sync can't work now: it is not offered, and says where that is put right.
  const sync = page.getByRole("region", { name: "Re-sync" });
  await expect(sync.getByRole("button", { name: "Re-sync now" })).toHaveCount(0);
  await sync.screenshot({ path: "shots/app-sync-waits.png" });
  await sync.getByRole("link", { name: "Go to Repository access" }).click();
  // Adding the repository again leads there too.
  await page.goto("/libraries/new");
  await page.getByLabel("Repository address").fill(`${GITHUB_URL}/acme/docs`);
  await page.getByLabel("This repository is private").uncheck();
  await check.click();
  await page.getByRole("link", { name: "Restore its access" }).click();
  // Connected right there; GitHub leads back to the library, and what is left is the sync.
  await access.getByRole("button", { name: "Continue on GitHub" }).click();
  await page.getByRole("button", { name: "Create GitHub App" }).click();
  await expect(page).toHaveURL(/\/libraries\/acme\/docs\/settings#access-heading$/);
  await expect(access.getByRole("button", { name: "Re-sync now" })).toBeVisible();
  await expectNoViolations(page, "a library an app reads again");
  await access.screenshot({ path: "shots/app-settings-again.png" });
  await access.getByRole("button", { name: "Re-sync now" }).click();
  await expect(sync.getByText(/checked/i)).toBeVisible();
  await expect(access.getByRole("list")).toHaveCount(0);
  await page.goto("/libraries/acme/docs?version=v1.4.0");
  await expect(page.getByRole("treeitem", { name: "docs", exact: true })).toBeVisible();
});
