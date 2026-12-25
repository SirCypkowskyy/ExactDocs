import assert from "node:assert/strict";
import { test } from "node:test";
import { topOf, windowTurn } from "./src/intro-camera.ts";
import { MOMENTS } from "./src/intro-sounds.ts";
import { cameraAt } from "./src/intro-space.ts";
import { at, DROP, END, MOVES, type Move, over } from "./src/intro-time.ts";

test("at most two things move at once in the intro film, and it is never still for long", () => {
  const names = Object.keys(MOVES) as Move[];
  let still = 0;
  for (let frame = 0; frame < over("waves"); frame++) {
    const moving = names.filter((name) => frame >= at(name) && frame < over(name));
    assert.ok(moving.length <= 2, `${frame}: ${moving.join()}`);
    still = moving.length ? 0 : still + 1;
    assert.ok(still < 2.5 * 60, `nothing moves up to ${frame}`);
  }
});

test("the camera and the window of the intro film change their speed without a kink", () => {
  const seen = (frame: number) => ({
    ...cameraAt(frame),
    window: windowTurn(frame),
    claude: topOf("claude", frame),
    codex: topOf("codex", frame),
  });
  const film = Array.from({ length: END }, (_, frame) => seen(frame));
  for (const name of Object.keys(film[0]) as (keyof (typeof film)[0])[]) {
    const changes = (list: number[]) => list.slice(1).map((value, i) => value - list[i]);
    const speed = changes(film.map((now) => now[name]));
    const most = Math.max(...speed.map(Math.abs));
    // A move that starts at once, or a cut, gets its whole speed in a frame.
    assert.ok(Math.max(...changes(speed).map(Math.abs)) < 0.2 * most, name);
  }
});

test("the intro film has only the pick in the silence of its music, and no two keys at once", () => {
  const silence = [DROP - 55, DROP - 1];
  for (const [name, { at: frames }] of Object.entries(MOMENTS)) {
    for (const frame of frames) {
      assert.ok(frame >= 0 && frame < END, name);
      if (name !== "pick") assert.ok(frame < silence[0] || frame > silence[1], name);
    }
  }
  const { at: keys } = MOMENTS.keys;
  assert.ok(keys.every((frame, i) => i === 0 || frame - keys[i - 1] >= 6));
});
