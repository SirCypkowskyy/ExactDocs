import assert from "node:assert/strict";
import { mkdtempSync, readFileSync, rmSync } from "node:fs";
import { createServer } from "node:http";
import type { AddressInfo } from "node:net";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { test } from "node:test";
import { leaks } from "../e2e/frame-check.ts";
import { linked, outdated, PAGES } from "./links.ts";
import { barAt, cutAt, pictureAt, Timeline, viewAt } from "./src/camera.ts";
import { LOCKUP } from "./src/lockup.ts";
import {
  captionsOf,
  INTRO,
  PAUSE,
  sceneStart,
  sentences,
  spoken,
  type VideoData,
  videoOf,
  videos,
} from "./src/scenes.ts";
import { introPose, OFF, ON, outroPose, type Pose, REST } from "./src/mole.ts";
import { chat, colored, json, PROGRAM, type Role, SYNTAX, type Token } from "./src/syntax.ts";
import { typing } from "./src/typing.ts";
import { speak } from "./voice.ts";

for (const video of videos) {
  for (const [i, scene] of video.scenes.entries()) {
    const line = `${video.id}-${i + 1}`;
    test(`${line}: the words have their times, and the line fits its scene`, () => {
      const captions = captionsOf(line);
      assert.equal(captions.map(({ text }) => text.trim()).join(" "), scene.voice, "run `pnpm words`");
      assert.ok(captions.every(({ startMs, endMs }) => startMs <= endMs));
      const end = (scene.voiceAt ?? PAUSE) + (captions.at(-1)?.endMs ?? 0) / 1000;
      assert.ok(end + PAUSE <= scene.seconds + 1e-9);
    });
  }
}

test("a piece of a film stays until the next one has a picture", () => {
  const shot = (...pictures: [number, string][]) => ({
    address: "",
    pictures: pictures.map(([at, file]) => ({ at, file })),
    parts: {},
    things: [],
  });
  const film = { page: shot([0, "a"]), scroll: shot([1 / 60, "b"], [2 / 60, "c"]) };
  const at = (frame: number) => pictureAt(film, [["page", 0], ["scroll", 10]], frame);
  assert.deepEqual([0, 9, 10, 11, 12, 99].map(at), ["a", "a", "a", "b", "c", "c"]);
});

test("the camera arrives in time and sees when the edge cuts something", () => {
  const looks = [
    { at: 0, left: 0, top: 0, zoom: 1 },
    { at: 100, left: 900, top: 10, zoom: 2 },
  ];
  assert.deepEqual(viewAt(looks, 40), { left: 0, top: 0, zoom: 1 });
  assert.deepEqual(viewAt(looks, 100), { left: 576, top: 10, zoom: 2 });
  const thing = (name: string, x: number) => ({ name, control: true, x, y: 20, width: 50, height: 20 });
  const things = [thing("out", 100), thing("cut", 550), thing("whole", 600)];
  const film = { page: { address: "", pictures: [{ at: 0, file: "a" }], parts: {}, things } };
  const names = (frame: number) => cutAt(film, [["page", 0]], looks, frame).map(({ name }) => name);
  assert.deepEqual([20, 70, 120].map(names), [[], [], ["cut"]]);
});

test("a timeline is written in its order, and the pointer clicks what was recorded", () => {
  const film = new Timeline().show("page", 0).click("open", 60, 0.5, 0.5);
  const target = { x: 100, y: 200, width: 40, height: 20 };
  const shot = { address: "", pictures: [], parts: { target }, things: [] };
  assert.deepEqual(film.cues, [["page", 0], ["open-hover", 48], ["open", 60]]);
  assert.deepEqual(film.stays({ "open-hover": shot }), [{ at: 50, x: 120, y: 210, click: 60 }]);
  assert.throws(() => film.show("late", 10), /comes before/);
  film.address(100, 200, 300);
  assert.deepEqual([100, 140, 260, 300].map((frame) => barAt(film, frame)), [0, 1, 1, 0]);
});

test("the lockup is the logo's file, letter by letter", () => {
  const file = readFileSync("../docs/assets/logo/exactdocs-lockup-dark.svg", "utf-8");
  assert.equal(Object.values(LOCKUP).join(""), file);
});

test("the mole stands as in the logo's file while the whole lockup is shown", () => {
  const numbers = ({ rightPaw, leftPaw, ...rest }: Pose) =>
    [rest, rightPaw, leftPaw].flatMap((part) => Object.values(part) as number[]);
  const away = (pose: Pose) => Math.max(...numbers(pose).map((n, i) => Math.abs(n - numbers(REST)[i])));
  for (let frame = 112; frame < 285; frame++) assert.ok(away(introPose(frame)) < 0.05, `intro ${frame}`);
  for (let frame = 111; frame < 199; frame++) assert.ok(away(outroPose(frame)) < 0.05, `outro ${frame}`);
  assert.ok(away(introPose(132)) === 0 && away(outroPose(150)) === 0);
  assert.equal(introPose(ON).press, 0.06);
  assert.equal(outroPose(OFF).press, 0.06);
});

test("a command is typed as it was recorded, in at most 2.5 seconds", () => {
  const lines = [{ text: "$ docker run -d \\" }, { text: ">   ghcr.io/sircypkowskyy/exactdocs:latest" }];
  const presses = typing(lines, 10, 118);
  const letters = lines.map(({ text }) => text.length - 2);
  assert.equal(presses.reduce((sum, press) => sum + press.letters, 0), letters[0] + letters[1]);
  assert.equal(presses.filter(({ enter }) => enter).length, 1);
  assert.ok(presses.every(({ at }, i) => at >= 10 && at <= 128 && at > (presses[i - 1]?.at ?? 0)));
});

test("the words of a command have the app's colours", () => {
  const css = readFileSync("../web/src/app/styles.css", "utf-8");
  const dark = css.slice(css.indexOf("\n.dark {"));
  for (const [role, color] of Object.entries(SYNTAX)) {
    assert.equal(dark.match(new RegExp(`--hl-${role}: (.+);`))?.[1], color, role);
  }
  assert.ok(css.slice(0, css.indexOf("\n.dark {")).includes(`--hl-type: ${PROGRAM};`));
  const roles = (...rows: string[]) =>
    colored(rows.map((text) => ({ text, code: true }))).map((tokens, row) => {
      assert.equal(tokens.map(({ text }) => text).join(""), rows[row]);
      return tokens.filter(({ text }) => text.trim()).map(({ text, role }) => `${text.trim()} ${role}`);
    });
  assert.deepEqual(
    roles(
      "$ docker run -d \\",
      ">   --name exactdocs \\",
      ">   -p 3000:3000 \\",
      ">   -v exactdocs-data:/data \\",
      ">   ghcr.io/sircypkowskyy/exactdocs:latest",
    ),
    [
      ["$ comment", "docker keyword", "run keyword", "-d type", "\\ comment"],
      ["> comment", "--name type", "exactdocs string", "\\ comment"],
      ["> comment", "-p type", "3000:3000 string", "\\ comment"],
      ["> comment", "-v type", "exactdocs-data:/data string", "\\ comment"],
      ["> comment", "ghcr.io/sircypkowskyy/exactdocs:latest title"],
    ],
  );
  assert.deepEqual(
    roles(
      "$ uvx exactdocs config \\",
      ">   --client claude \\",
      ">   --url http://localhost:3000 \\",
      ">   --username maya \\",
      ">   --new-token > .mcp.json",
    ),
    [
      ["$ comment", "uvx keyword", "exactdocs keyword", "config keyword", "\\ comment"],
      ["> comment", "--client type", "claude string", "\\ comment"],
      ["> comment", "--url type", "http://localhost:3000 string", "\\ comment"],
      ["> comment", "--username type", "maya string", "\\ comment"],
      ["> comment", "--new-token type", "> comment", ".mcp.json string"],
    ],
  );
  const image = "registry.acme.invalid/payments:1.3";
  assert.deepEqual(roles(`docker pull ${image}`, `docker run --rm -p 8080:8080 ${image}`), [
    ["docker keyword", "pull keyword", `${image} title`],
    ["docker keyword", "run keyword", "--rm type", "-p type", "8080:8080 string", `${image} title`],
  ]);
  assert.deepEqual(roles(`echo "a b" '$c' $HOME`), [["echo keyword", '"a b" string', "'$c' string", "$HOME undefined"]]);
  const folded = [{ text: "$ docker -v exactdocs-d", code: true }, { text: "ata:/data", folded: true }];
  assert.deepEqual(colored(folded)[1], [{ text: "ata:/data", from: 0, role: "string" }]);
  assert.deepEqual(colored([{ text: "docker is output" }]), [[{ text: "docker is output", from: 0 }]]);
});

test("a session with the agent and a JSON file keep their text and get their colours", () => {
  const roles = (color: (lines: { text: string }[]) => Token[][], ...rows: string[]) =>
    color(rows.map((text) => ({ text }))).map((tokens, row) => {
      assert.equal(tokens.map(({ text }) => text).join(""), rows[row]);
      const found: [string, Role | undefined][] = tokens.filter(({ text }) => text.trim()).map(({ text, role }) => [text.trim(), role]);
      return Object.fromEntries(found);
    });
  const [, call, rest, result, command, answer] = roles(
    chat,
    "❯ How do I start it?",
    '⏺ exactdocs - Query documentation (MCP)(libraryId: "/acme/store", query: "start',
    '  the sandbox", tokens: 5)',
    "  ⎿  Source: https://example.com/a",
    "     docker pull registry.acme.invalid/payments:1.3",
    "⏺ Commit: 4c950dc",
  );
  assert.equal(call['"/acme/store"'], "string");
  assert.equal(call['"start'], "string");
  assert.equal(rest['the sandbox"'], "string", "a string goes on in the next row");
  assert.equal(result["https://example.com/a"], "string");
  assert.equal(command["registry.acme.invalid/payments:1.3"], "title");
  assert.equal(answer["Commit:"], "type");
  assert.deepEqual(roles(json, '  "url": "http://localhost:3000/mcp",'), [
    { '"url"': "keyword", ":": "comment", '"http://localhost:3000/mcp"': "string", ",": "comment" },
  ]);
});

const VIDEO: VideoData = {
  id: "demo",
  title: "Demo",
  youtube: "",
  scenes: [
    { voice: "First line. BM25 it is.", seconds: 5 },
    { voice: "The second line.", seconds: 4 },
  ],
};

test("names are spelled out for the voice only", () => {
  assert.equal(spoken("Ask v1.3.0 with BM25"), "Ask version one point three with B M twenty-five");
  assert.match(sentences(videoOf("read-search")).map(({ text }) => text).join(" "), /BM25 matches/);
});

test("the .srt has a cue per sentence, after the intro", () => {
  const setup = videoOf("setup");
  const cues = sentences(setup);
  assert.equal(cues.length, 8);
  assert.equal(cues[0].text, "If you have Docker, this is the whole install.");
  assert.ok(cues[0].startMs > (INTRO + PAUSE) * 1000);
  assert.ok(cues.every(({ startMs }, i) => startMs >= (cues[i - 1]?.endMs ?? 0)));
  assert.ok((cues.at(-1)?.endMs ?? 0) < sceneStart(setup, setup.scenes.length) * 1000);
});

test("a video is on its page and in the README once it has a YouTube ID", () => {
  const page = "a\n<!-- videos: demo -->\n<!-- videos: end -->\nb";
  assert.equal(linked(page, [VIDEO]), page);
  const ready = linked(page, [{ ...VIDEO, youtube: "abc" }]);
  assert.match(ready, /!\[type:video\]\(\S+\/embed\/abc\)\{ title="Video: Demo" loading=lazy \}/);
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
    "It is on git.example.com. docs/guide/install.md in v1.4.0 at 4d22cd3",
  ]) {
    assert.ok(!seen(text), text);
  }
});
