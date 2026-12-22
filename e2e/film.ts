// Films a page whole, as the video shows it: a picture for every frame in which something moves, at
// three pixels per CSS pixel. The page's own animations are stopped and moved on by one frame of the
// video for each picture, so a slow machine doesn't show and every run looks the same. The pointer
// isn't in the pictures: videos/src/film.tsx draws it, at the places written down here. A window may
// be smaller than STAGE, with its shape: everything in it is larger then, and its places too.
import { mkdirSync, rmSync, writeFileSync } from "node:fs";
import type { Locator, Page } from "@playwright/test";
import type { Box, Shot, Thing } from "../videos/src/recording";
import { KEY, STAGE } from "../videos/src/recording";
import { boxOf, textIn } from "./capture";
import { checkText } from "./take";

const PUBLIC = "../videos/public";
const FRAME = 1000 / 60;
/** FILM_QUICK=1 takes only the last picture of each piece: enough to work on a film. */
const quick = !!process.env.FILM_QUICK;

type Parts = Record<string, Locator>;

export class Film {
  private readonly shots: Record<string, Shot> = {};
  private readonly folder: string;
  private pictures = 0;
  private last: Buffer | undefined;
  /** The answers of the server wait for this. */
  private gate: Promise<void> | undefined;
  private readonly gated = new WeakSet<Page>();

  constructor(
    private page: Page,
    private readonly name: string,
  ) {
    this.folder = `films/${name}`;
    rmSync(`${PUBLIC}/${this.folder}`, { recursive: true, force: true });
    mkdirSync(`${PUBLIC}/${this.folder}`, { recursive: true });
  }

  /** The same film, on another page. */
  on(page: Page): this {
    this.page = page;
    return this;
  }

  /** Moves the pointer to `target`, for a rest or a click there. */
  hover = async (name: string, target: Locator) => {
    await target.waitFor();
    const { x, y, width, height } = await boxOf(target);
    await this.motion(name, () => this.page.mouse.move(x + width / 2, y + height / 2), 0.2, { target });
  };

  /** Moves the pointer to `target`, in a piece called `<name>-hover`, and clicks it. */
  click = async (name: string, target: Locator, seconds = 0.4, seen?: Locator) => {
    await this.hover(`${name}-hover`, target);
    await this.motion(name, () => target.click(), seconds, {}, seen);
  };

  /** Clicks `link` to the page that has `seen`, which arrives `by` pixels down: the window then ends
   * between two rows of it, not in one. What `ready` does there is not in the film. */
  open = async (name: string, link: Locator, seen: Locator, by: number, ready = async () => {}) => {
    await this.hover(`${name}-hover`, link);
    const { x, y, width, height } = await boxOf(link);
    const act = async () => {
      await link.click();
      await seen.waitFor();
      await ready();
      await this.page.mouse.move(x + width / 2, y + height / 2);
      await this.page.evaluate((top) => scrollBy({ top, behavior: "instant" }), by);
    };
    await this.motion(name, act, 0.4);
  };

  /** Clicks `target` and shows the page while it waits for the answer. */
  ask = async (name: string, target: Locator, seconds = 0.6) => {
    await this.hover(`${name}-hover`, target);
    await this.waiting(name, () => target.click(), seconds);
  };

  /** Types `text` where the caret is, a letter in each `KEY` seconds. */
  type = (name: string, text: string) =>
    this.shot(name, {}, async (picture) => {
      for (const [i, letter] of [...text].entries()) {
        await this.page.keyboard.type(letter);
        await this.finish();
        await picture((i + 1) * KEY);
      }
    });

  /** The page as it is, at rest. */
  still = (name: string, parts: Parts = {}) =>
    this.shot(name, parts, async (picture) => {
      await this.page.waitForLoadState("networkidle");
      await this.page.evaluate(() => document.fonts.ready);
      await this.finish();
      await picture(0);
    });

  /** What `act` sets off, for `seconds`. The film starts when `seen` is on the page: the wait for a
   * server is not in it. */
  motion = (name: string, act: () => Promise<unknown>, seconds: number, parts: Parts = {}, seen?: Locator) =>
    this.shot(name, parts, async (picture) => {
      await this.hold();
      await act();
      await seen?.waitFor();
      await this.run(picture, seconds);
    });

  /** What the page shows while it waits for an answer to `act`: the answer is held back until
   * `seconds` of it are filmed. */
  waiting = (name: string, act: () => Promise<unknown>, seconds: number) =>
    this.shot(name, {}, async (picture) => {
      let answer = () => {};
      const held = new Promise<void>((done) => {
        answer = done;
      });
      if (!this.gated.has(this.page)) {
        this.gated.add(this.page);
        await this.page.route("**/api/v1/**", async (route) => {
          await this.gate;
          await route.fallback();
        });
      }
      this.gate = held;
      await this.hold();
      await act();
      await this.run(picture, seconds);
      await this.hold(); // what the answer sets off belongs to the next piece
      answer();
    });

  /** Scrolls the page down by `distance` pixels. */
  scroll = (name: string, distance: number, seconds = 0.8, parts: Parts = {}) =>
    this.shot(name, parts, async (picture) => {
      const from = await this.page.evaluate(() => scrollY);
      const steps = Math.round(seconds * 60);
      for (let i = quick ? steps : 1; i <= steps; i++) {
        const p = i / steps;
        const eased = p < 0.5 ? 4 * p ** 3 : 1 - (2 - 2 * p) ** 3 / 2;
        await this.page.evaluate((y) => scrollTo({ top: y, behavior: "instant" }), from + distance * eased);
        await picture(i / 60);
      }
    });

  /** Stops every animation where it starts, until the next `run`. */
  private hold = () =>
    this.page.evaluate(() => {
      const film = globalThis as unknown as { stop?: () => void };
      film.stop ??= () => {
        for (const animation of document.getAnimations()) {
          if (animation.timeline === document.timeline) animation.pause();
        }
      };
      for (const event of ["animationstart", "transitionrun"]) document.addEventListener(event, film.stop);
    });

  /** Pictures of `seconds`, with the animations of the page moved on by a frame for each. */
  private async run(picture: (at: number) => Promise<void>, seconds: number) {
    const last = Math.round(seconds * 60);
    for (let i = 0; i <= last; i += quick ? last || 1 : 1) {
      await this.page.evaluate((now) => {
        const film = globalThis as unknown as { started?: Map<Animation, number>; stop: () => void };
        for (const event of ["animationstart", "transitionrun"]) document.removeEventListener(event, film.stop);
        if (now === 0 || !film.started) film.started = new Map();
        for (const animation of document.getAnimations()) {
          if (animation.timeline !== document.timeline) continue; // it follows the scrolling
          const from = film.started.get(animation) ?? now;
          film.started.set(animation, from);
          const end = Number(animation.effect?.getComputedTiming().endTime);
          if (now - from >= end) animation.finish();
          else {
            animation.pause();
            animation.currentTime = now - from;
          }
        }
      }, i * FRAME);
      await picture(i / 60);
    }
    await this.finish();
  }

  /** The end of every animation that has one; a spinner goes on. */
  private finish = () =>
    this.page.evaluate(() => {
      for (const animation of document.getAnimations()) {
        if (animation.timeline !== document.timeline) continue;
        if (Number.isFinite(Number(animation.effect?.getComputedTiming().endTime))) animation.finish();
        else animation.play();
      }
    });

  private async shot(name: string, parts: Parts, act: (picture: (at: number) => Promise<void>) => Promise<void>) {
    const shot: Shot = { address: "", pictures: [], parts: {}, things: [] };
    await act(async (at) => {
      await this.check();
      const picture = await this.page.screenshot({ caret: "initial" });
      shot.things = (await this.page.evaluate(things, this.window)).map(this.large);
      await this.check();
      if (shot.pictures.length && this.last?.equals(picture)) return; // nothing moved
      this.last = picture;
      const file = `${this.folder}/${this.pictures++}.png`;
      writeFileSync(`${PUBLIC}/${file}`, picture);
      shot.pictures.push({ at, file });
    });
    for (const [part, locator] of Object.entries(parts)) {
      shot.parts[part] = this.large(await boxOf(locator));
    }
    shot.address = this.page.url().replace("http://", "");
    this.shots[name] = shot;
    writeFileSync(`${PUBLIC}/films/${this.name}.json`, JSON.stringify(this.shots, null, 1));
  }

  private get window() {
    const window = this.page.viewportSize();
    if (!window) throw new Error("the page has no window");
    return window;
  }

  /** Something in the window, as large as it is in one of STAGE's size. */
  private large = <T extends Box>(box: T): T => {
    const scale = STAGE.width / this.window.width;
    const [x, y, width, height] = [box.x, box.y, box.width, box.height].map((n) => n * scale);
    return { ...box, x, y, width, height };
  };

  private check = async () => checkText(await textIn(this.page, { x: 0, y: 0, ...STAGE } as Box));
}

/** The controls and the lines of text in the window, whole: also what its edge or a bar that stays at
 * the top cuts off. */
function things({ width, height }: { width: number; height: number }): Thing[] {
  const found: Thing[] = [];
  const bars = [...document.querySelectorAll("header, nav, [class*=sticky]")].filter((e) => {
    const { top, width: wide } = e.getBoundingClientRect();
    return /sticky|fixed/.test(getComputedStyle(e).position) && top <= 0 && wide > width * 0.9;
  });
  const roof = Math.max(0, ...bars.map((bar) => bar.getBoundingClientRect().bottom));
  const add = (element: Element, rect: DOMRect, name: string, control: boolean) => {
    const { x, y, width: wide, height: high } = rect;
    const inBar = bars.some((bar) => bar.contains(element));
    const top = inBar ? 0 : roof;
    if (wide < 4 || high < 4 || x >= width || x + wide <= 0 || y >= height || y + high <= top + 1) return;
    if (!element.checkVisibility({ opacityProperty: true, visibilityProperty: true })) return;
    const cut = x < 0 || y < top - 1 || x + wide > width || y + high > height;
    found.push({ x, y, width: wide, height: high, name: name.trim().slice(0, 40), control, ...(cut && { cut }) });
  };
  for (const e of document.querySelectorAll("button, input, select, textarea, summary, a[class*=button i]")) {
    if (e.id === "read-only-cursor-text-area") continue; // GitHub's, unseen over the lines of a file
    add(e, e.getBoundingClientRect(), e.getAttribute("aria-label") || e.textContent || e.id, true);
  }
  const texts = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  while (texts.nextNode()) {
    const { currentNode: node } = texts;
    if (!node.textContent?.trim() || !node.parentElement) continue;
    const range = document.createRange();
    range.selectNodeContents(node);
    for (const rect of range.getClientRects()) add(node.parentElement, rect, node.textContent, false);
  }
  return found;
}
