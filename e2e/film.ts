// Films a page whole, as the video shows it: a picture for every frame in which something moves, at
// three pixels per CSS pixel. The page's own animations are stopped and moved on by one frame of the
// video for each picture, so a slow machine doesn't show and every run looks the same. The pointer
// isn't in the pictures: videos/src/film.tsx draws it, at the places written down here.
import { mkdirSync, rmSync, writeFileSync } from "node:fs";
import type { Locator, Page, Request, Route } from "@playwright/test";
import type { Box, Shot } from "../videos/src/recording";
import { boxOf, textIn } from "./capture";
import { checkText } from "./take";

const PUBLIC = "../videos/public";
const FRAME = 1000 / 60;
/** The size of the page, which fills the frame of the video. */
export const STAGE = { width: 1280, height: 720 };

type Parts = Record<string, Locator>;

export class Film {
  private readonly shots: Record<string, Shot> = {};
  private readonly folder: string;
  private pictures = 0;
  private last: Buffer | undefined;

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
      const asked: Request[] = [];
      const wait = async (route: Route) => {
        asked.push(route.request());
        await held;
        await route.fallback();
      };
      await this.page.route("**/api/v1/**", wait);
      await this.hold();
      await act();
      await this.run(picture, seconds);
      await this.hold(); // what the answer sets off belongs to the next piece
      answer();
      // Only then: without this route, Playwright would answer what it still holds a second time.
      await Promise.all(asked.map((request) => request.response()));
      await this.page.unroute("**/api/v1/**", wait);
    });

  /** Scrolls the page down by `distance` pixels. */
  scroll = (name: string, distance: number, seconds: number, parts: Parts = {}) =>
    this.shot(name, parts, async (picture) => {
      const from = await this.page.evaluate(() => scrollY);
      const steps = Math.round(seconds * 60);
      for (let i = 1; i <= steps; i++) {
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
    for (let i = 0; i <= Math.round(seconds * 60); i++) {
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
    const shot: Shot = { pictures: [], parts: {} };
    await act(async (at) => {
      await this.check();
      const picture = await this.page.screenshot({ caret: "initial" });
      await this.check();
      if (shot.pictures.length && this.last?.equals(picture)) return; // nothing moved
      this.last = picture;
      const file = `${this.folder}/${this.pictures++}.png`;
      writeFileSync(`${PUBLIC}/${file}`, picture);
      shot.pictures.push({ at, file });
    });
    for (const [part, locator] of Object.entries(parts)) shot.parts[part] = await boxOf(locator);
    this.shots[name] = shot;
    writeFileSync(`${PUBLIC}/films/${this.name}.json`, JSON.stringify(this.shots, null, 1));
  }

  private check = async () => checkText(await textIn(this.page, { x: 0, y: 0, ...STAGE } as Box));
}
