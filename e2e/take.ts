// Records a scene as pictures of the page, one for each change on screen, on a clock of its own:
// a typed letter takes 70 ms of the video however long its picture took. So the text is sharp,
// the pace is the same in every take, and a slow machine or a slow agent doesn't show. The
// pointer isn't in the pictures. Its places are written down, and Remotion draws it.
import { mkdirSync, rmSync, writeFileSync } from "node:fs";
import { hostname, userInfo } from "node:os";
import type { Locator, Page } from "@playwright/test";
import { type Box, PAGE, type Recording } from "../videos/src/recording";
import { type VideoData, videos } from "../videos/src/scenes";
import { leaks } from "./frame-check";
import { env } from "./stable";

const PUBLIC = "../videos/public";
const SECRETS = [userInfo().username, hostname(), hostname().split(".")[0], env("SHOTS_PASSWORD")];
const MOVE = 0.75; // a pointer move: 0.6 s, then a short rest
const KEY = 0.07;

/** Something on the page, or a part of it that is no element. */
type Target = Locator | Box;

/** The smallest box around all of `boxes`. */
function around(boxes: Box[]): Box {
  const x = Math.min(...boxes.map((b) => b.x));
  const y = Math.min(...boxes.map((b) => b.y));
  const width = Math.max(...boxes.map((b) => b.x + b.width)) - x;
  return { x, y, width, height: Math.max(...boxes.map((b) => b.y + b.height)) - y };
}

/** An error if `text` has something that must not be in a video. */
export function checkText(text: string) {
  const found = leaks(text, SECRETS);
  if (found.length) throw new Error(`the frame would show ${found.join(" and ")}`);
}

/** The same for all text on the page. */
export const check = async (page: Page) =>
  checkText(
    await page.evaluate(() => {
      const fields = [...document.querySelectorAll("input, textarea")] as HTMLInputElement[];
      const typed = fields.filter((field) => field.type !== "password").map((f) => f.value);
      return [document.body.innerText, ...typed].join("\n");
    }),
  );

export class Take {
  readonly page: Page;
  private readonly video: VideoData;
  private folder = "";
  private at = 0;
  private recording: Recording = { pictures: [], pointer: [], camera: [] };
  private first = true;
  private last: Promise<unknown> = Promise.resolve();

  constructor(page: Page, id: string) {
    this.page = page;
    const video = videos.find((v) => v.id === id);
    if (!video) throw new Error(`scenes.json has no video ${id}`);
    this.video = video;
  }

  /** Records scene `number`. `act` takes the scene's `action` seconds, then the callout appears. */
  async scene(number: number, act: () => Promise<void>) {
    this.folder = `recordings/${this.video.id}/${number}`;
    rmSync(`${PUBLIC}/${this.folder}`, { recursive: true, force: true });
    mkdirSync(`${PUBLIC}/${this.folder}`, { recursive: true });
    this.at = 0;
    this.recording = { pictures: [], pointer: [], camera: [] };
    if (this.first) this.recording.camera.push({ at: 0, cut: true });
    this.first = false;
    await this.picture();
    await act();
    await this.settle(); // what stays up while the callout is read
    const { action } = this.video.scenes[number - 1];
    if (Math.abs(this.at - action) > 0.06) {
      throw new Error(`scene ${number}: set "action" to ${this.at.toFixed(1)} in scenes.json`);
    }
    const file = `${PUBLIC}/${this.folder}/recording.json`;
    writeFileSync(file, JSON.stringify(this.recording, null, 1));
  }

  /** Runs `step` when the ones before it are done: nothing is written during a picture. */
  exclusive<T>(step: () => Promise<T>): Promise<T> {
    const result = this.last.then(step);
    this.last = result.catch(() => {});
    return result;
  }

  /** The page as it is now, `at` seconds into the scene. Its text is checked before and after the
   * picture, and only then is the picture saved. */
  picture = (at = this.at) =>
    this.exclusive(async () => {
      await check(this.page);
      const file = `${this.folder}/${this.recording.pictures.length}.png`;
      const picture = await this.page.screenshot({ caret: "initial" });
      await check(this.page);
      writeFileSync(`${PUBLIC}/${file}`, picture);
      this.recording.pictures.push({ at, file });
    });

  wait(seconds: number) {
    this.at += seconds;
  }

  /** Everything loaded and faded in (a spinner may go on), then a picture. */
  async settle() {
    await this.page.waitForLoadState("networkidle");
    await this.page.evaluate(async () => {
      await document.fonts.ready;
      const ending = document
        .getAnimations()
        .filter((a) => a.effect?.getComputedTiming().iterations !== Number.POSITIVE_INFINITY);
      await Promise.all(ending.map((a) => a.finished.catch(() => {})));
    });
    await this.picture();
  }

  async move(to: Locator, click = false) {
    await to.scrollIntoViewIfNeeded();
    const box = await this.box(to);
    const [x, y] = [box.x + Math.min(box.width / 2, 200), box.y + box.height / 2];
    this.at += MOVE;
    await this.page.mouse.move(x, y);
    this.recording.pointer.push({ at: this.at - 0.15, x, y });
    await this.picture();
    if (!click) return;
    this.recording.pointer.push({ at: this.at, x, y, click });
    await this.page.mouse.click(x, y);
    this.at += 0.1;
    await this.settle();
  }

  click = (to: Locator) => this.move(to, true);

  /** Clicks the field and types, a picture for each letter. */
  async type(field: Locator, text: string, key = KEY) {
    await this.click(field);
    for (const letter of text) {
      await this.page.keyboard.type(letter);
      this.at += key;
      await this.picture();
    }
  }

  /** Chooses in a native select box. The browser draws its list outside the page, where no
   * recording of the page sees it, so the pointer rests on the field and the value changes. */
  async choose(select: Locator, option: string) {
    await this.move(select);
    this.recording.pointer.push({ ...this.recording.pointer.at(-1)!, at: this.at, click: true });
    await select.selectOption(option);
    this.at += 0.3;
    await this.settle();
  }

  /** The scene's line is about what shows now, so the voice waits for it. */
  say() {
    this.recording.voiceAt = this.at;
  }

  /** Scrolls until the middle of `to` is at `y`, a picture per frame. */
  async scroll(to: Locator, y = PAGE.height / 2) {
    const box = await this.box(to);
    const distance = box.y + box.height / 2 - y;
    const steps = 20;
    for (let i = 1; i <= steps; i++) {
      const eased = (p: number) => p * p * (3 - 2 * p);
      await this.page.mouse.wheel(0, distance * (eased(i / steps) - eased((i - 1) / steps)));
      this.at += 1 / 30;
      await this.picture();
    }
  }

  /** Shows what happens until `done` is on the page, fitted into `seconds` of the video. */
  follow = (done: Locator, seconds: number) =>
    this.fitted(seconds, async (picture) => {
      const started = Date.now();
      const taken = () => (Date.now() - started) / 1000;
      do await picture(taken());
      while (!(await done.isVisible()) && taken() < 180);
      await done.waitFor({ timeout: 1000 });
      await picture(taken());
      return taken();
    });

  /** Fits what `act` shows into `seconds` of the video. It says when each picture was, in seconds
   * since it started, and returns how long it took. */
  async fitted(seconds: number, act: (picture: (at: number) => Promise<void>) => Promise<number>) {
    const first = this.recording.pictures.length;
    const taken = await act(this.picture);
    for (const picture of this.recording.pictures.slice(first)) {
      picture.at = this.at + (picture.at * seconds) / (taken || 1);
    }
    this.at += seconds;
  }

  /** Frames `targets` from now on; without any, the whole page. */
  async zoom(...targets: Target[]) {
    const box = targets.length ? await this.box(...targets) : undefined;
    this.recording.camera.push({ at: this.at, box });
  }

  /** What the callout points at, and the side it goes on. */
  async point(target: Target, side?: Recording["side"]) {
    this.recording.target = await this.box(target);
    this.recording.side = side;
  }

  /** The next scene starts on another page: the camera jumps and the pointer starts anew. */
  cut() {
    this.first = true;
  }

  /** Where the pointer is before its first move. */
  pointerAt(x: number, y: number) {
    this.recording.pointer.push({ at: 0, x, y });
  }

  private async box(...targets: Target[]): Promise<Box> {
    const boxes = await Promise.all(targets.map((t) => ("x" in t ? t : t.boundingBox())));
    return around(
      boxes.map((box, i) => {
        if (!box) throw new Error(`${targets[i]} is not on the page`);
        return box;
      }),
    );
  }
}
