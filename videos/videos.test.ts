import assert from "node:assert/strict";
import { mkdtempSync, readFileSync, rmSync } from "node:fs";
import { createServer } from "node:http";
import type { AddressInfo } from "node:net";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { test } from "node:test";
import { leaks } from "../e2e/frame-check.ts";
import { linked, outdated, PAGES } from "./links.ts";
import { place, project, viewOf } from "./src/layout.ts";
import {
  calloutSeconds,
  captions,
  PAUSE,
  spoken,
  type VideoData,
  videos,
  voiceSeconds,
  voiceStart,
  words,
} from "./src/scenes.ts";
import { speak } from "./voice.ts";

for (const video of videos) {
  for (const [i, scene] of video.scenes.entries()) {
    test(`${video.id} ${i + 1}: there is time to read the callout and to say the line`, () => {
      assert.ok(words(scene.callout) <= 12, "a callout has at most 12 words");
      assert.ok(scene.action + calloutSeconds(scene.callout) <= scene.seconds + 1e-9);
      assert.ok(voiceSeconds(scene) + 2 * PAUSE <= scene.seconds + 1e-9);
    });
  }
}

const VIDEO: VideoData = {
  id: "demo",
  title: "Demo",
  youtube: "",
  scenes: [
    { callout: "One", voice: "First line. BM25 it is.", seconds: 5, action: 1 },
    { callout: "Two", voice: "The second line.", seconds: 4, action: 1 },
  ],
};

const LINES = [
  { at: 0.5, seconds: 4 },
  { at: 1, seconds: 2 },
];

test("names are spelled out for the voice only", () => {
  assert.equal(spoken("Ask v1.3.0 with BM25"), "Ask version one point three with B M twenty-five");
  assert.match(captions(VIDEO, LINES), /BM25 it is\./);
});

test("captions follow the scenes, a cue per sentence", () => {
  const times = [...captions(VIDEO, LINES).matchAll(/^(\S+) --> (\S+)$/gm)].map(([, a, b]) => [a, b]);
  assert.equal(times.length, 3);
  assert.equal(times[0][0], "00:00:00,500");
  assert.equal(times[0][1], times[1][0]);
  assert.deepEqual(times[2], ["00:00:06,000", "00:00:08,000"]);
});

test("a line starts with what it is about, with half a second of silence at both ends", () => {
  const [scene] = VIDEO.scenes; // 5 seconds
  assert.equal(voiceStart(scene, 2), 0.5);
  assert.equal(voiceStart(scene, 2, 0.1), 0.5);
  assert.equal(voiceStart(scene, 2, 1.7), 1.7);
  assert.equal(voiceStart(scene, 2, 4), 2.5);
});

test("a video is on its page and in the README once it has a YouTube ID", () => {
  const page = "a\n<!-- videos: demo -->\n<!-- videos: end -->\nb";
  assert.equal(linked(page, [VIDEO]), page);
  const ready = linked(page, [{ ...VIDEO, youtube: "abc" }]);
  assert.match(ready, /youtube-nocookie\.com\/embed\/abc" title="Video: Demo" loading="lazy"/);
  assert.equal(linked(ready, [{ ...VIDEO, youtube: "abc" }]), ready);
  assert.equal(linked(ready, [VIDEO]), page);
  const readme = linked(page.replace("demo", "all"), [{ ...VIDEO, youtube: "abc" }, VIDEO]);
  assert.equal(readme.match(/<img/g)?.length, 1);
  assert.doesNotMatch(readme, /iframe/);

  const marked = PAGES.map((path) => readFileSync(`../${path}`, "utf-8")).join("");
  for (const id of ["all", ...videos.map((video) => video.id)]) {
    assert.equal(marked.split(`<!-- videos: ${id} -->`).length, 2, id);
  }
  assert.deepEqual(outdated().map(({ path }) => path), [], "run `pnpm links`");
});

test("the camera stays on the page and sharp", () => {
  const corner = viewOf({ x: 1300, y: 10, width: 100, height: 30 });
  assert.equal(corner.zoom, 1.5);
  assert.deepEqual(project(corner, 1440, 0), { x: 1920, y: 0 });
  assert.equal(viewOf({ x: 0, y: 0, width: 1440, height: 400 }).zoom, 1);
});

test("a callout goes below its target, above it, or off it", () => {
  const box = { x: 600, width: 200, height: 40 };
  assert.equal(place(viewOf(), { ...box, y: 100 }).side, "below");
  assert.equal(place(viewOf(), { ...box, y: 700 }).side, "above");
  assert.equal(place(viewOf(), { ...box, y: 300 }, "above").side, "above");
  assert.equal(place(viewOf(), { ...box, y: 300 }, "left").x < 800, true);
  assert.equal(place(viewOf(), { x: 0, y: 0, width: 1440, height: 810 }).side, "none");
  assert.ok(place(viewOf(), { ...box, x: 0, y: 300, width: 1440 }, "right").x + 520 <= 1880);
  assert.ok(place(viewOf(), { ...box, x: 0, y: 300 }, "left").x - 520 >= 40);
  for (const x of [0, 200, 700, 1200, 1380]) {
    const at = place(viewOf(), { x, y: 100, width: 60, height: 20 });
    for (const width of [300, 760]) {
      assert.ok(at.x - at.along * width >= 40 && at.x + (1 - at.along) * width <= 1880);
    }
  }
});

test("only new and changed lines are spoken, and a long one is reported", async (t) => {
  const out = mkdtempSync(join(tmpdir(), "voice-"));
  const asked: { url?: string; key?: string | string[]; text: string }[] = [];
  const api = createServer(async (request, response) => {
    const body = JSON.parse(Buffer.concat(await Array.fromAsync(request)).toString());
    asked.push({ url: request.url, key: request.headers["xi-api-key"], text: body.text });
    if (body.text === "refused") {
      response.writeHead(401);
      const detail = { status: "invalid_api_key", message: "k-secret is not a key" };
      return response.end(JSON.stringify({ detail }));
    }
    response.end(Buffer.alloc(16_000 * 3.5)); // 3.5 seconds at 128 kbit/s
  });
  await new Promise<void>((done) => api.listen(0, "127.0.0.1", done));
  t.after(() => {
    api.close();
    rmSync(out, { recursive: true });
  });
  const where = { api: `http://127.0.0.1:${(api.address() as AddressInfo).port}`, key: "k-secret", out };
  const settings = { voiceId: "v", model_id: "m", voice_settings: { stability: 0.5 } };
  const run = (video: VideoData, with_ = settings) =>
    speak([video], with_ as Parameters<typeof speak>[1], where);

  assert.deepEqual(await run(VIDEO), ["demo-2: 3.5 s of speech in a scene of 4 s"]);
  assert.equal(asked[0].url, "/v1/text-to-speech/v?output_format=mp3_44100_128");
  assert.equal(asked[0].key, "k-secret");
  assert.equal(asked[0].text, "First line. B M twenty-five it is.");
  assert.equal(readFileSync(join(out, "demo-1.mp3")).length, 56_000);

  await run(VIDEO);
  assert.equal(asked.length, 2, "nothing changed, nothing is sent");
  const [first, second] = VIDEO.scenes;
  const edited = { ...VIDEO, scenes: [first, { ...second, voice: "A new line." }] };
  await run(edited);
  assert.deepEqual(asked.slice(2).map((a) => a.text), ["A new line."]);
  await run(edited, { ...settings, voiceId: "other" });
  assert.equal(asked.length, 5, "another voice speaks every line again");

  const refused = { ...VIDEO, scenes: [first, { ...second, voice: "refused" }] };
  await assert.rejects(run(refused, { ...settings, voiceId: "other" }), /: demo-2: ElevenLabs answered 401 invalid_api_key$/);
  await run(VIDEO, { ...settings, voiceId: "other" });
  assert.equal(asked.at(-1)?.text, "The second line.");
});

test("the frame check finds what must not be on screen", () => {
  const seen = (text: string) => leaks(text, ["ada", "her-laptop", "zoë"]).length > 0;
  for (const text of [
    "Bearer exd_Ab12cd34ef56",
    "Bearer exd_Ab\n12cd34ef56", // a terminal wraps it
    "exd_YOUR_TOKENab12",
    "exd_YOUR_TOKEN-ab12",
    "key: Zq81hVbT0sLkP3xWc9RmE5yN",
    "ada@mail.test",
    "demo@example.com",
    "lena@example.com.other.org",
    "ssh someone@laptop",
    "cd /Users/someone/shop",
    "cd /home/józef",
    "cd /Users/ł",
    "Signed in as Ada",
    "Signed in as a\n  da at last",
    "zoë",
    "her-laptop:~ $",
    "http://127.0.0.1:53124/",
    "10.0.0.7",
    "http://localhost:30001/",
    "http://git.exam/acme",
    "https://git.example.com.other.org/acme",
    "docs.corp.net",
    "printer.local",
    "Claude Max",
  ]) {
    assert.ok(seen(text), text);
  }
  for (const text of [
    "exd_yLKA… exd_YOUR_TOKEN",
    "exd_YOUR_TOKEN\nCopy",
    "lena@example.com, http://git.example.com/acme/payments.git",
    "Repository address\nhttp://git.exam\nCheck",
    "http://localhost:3000, canada, maya",
    "queued /acme/store@v2.2.0 (279476d)",
    "It is on git.example.com. docs/guide/install.md in v1.4.0 at fc5c414",
  ]) {
    assert.ok(!seen(text), text);
  }
});
