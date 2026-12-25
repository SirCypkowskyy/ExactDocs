import assert from "node:assert/strict";
import { test } from "node:test";
import { MOMENTS } from "./src/intro-sounds.ts";
import { showsPlan, viewOf, windowTurn } from "./src/intro-camera.ts";
import { cameraAt } from "./src/intro-space.ts";
import { DARK, DROP, END, PICK } from "./src/intro-time.ts";

test("the camera and the things of the intro film change their speed without a kink", () => {
  const values = { ...cameraAt(0), window: 0, claude: 0, codex: 0 };
  const at = (frame: number): typeof values => ({
    ...cameraAt(frame),
    window: windowTurn(frame),
    claude: viewOf("claude", frame).cell,
    codex: viewOf("codex", frame).cell,
  });
  const film = Array.from({ length: END }, (_, frame) => at(frame));
  for (const name of Object.keys(values) as (keyof typeof values)[]) {
    const changes = (list: number[]) => list.slice(1).map((value, i) => value - list[i]);
    const speed = changes(film.map((now) => now[name]));
    const most = Math.max(...speed.map(Math.abs));
    // A move that starts at once, or a cut, gets its whole speed in a frame.
    assert.ok(Math.max(...changes(speed).map(Math.abs)) < 0.15 * most, name);
  }
});

test("the intro film never shows where the plan of the account was", () => {
  for (let frame = DARK; frame < END; frame++) assert.ok(!showsPlan(frame), String(frame));
});

test("the intro film has only the pick in the silence of its music, and no two keys at once", () => {
  const silence = [DROP - 55, DROP - 1];
  for (const [name, { at }] of Object.entries(MOMENTS)) {
    for (const frame of at) {
      assert.ok(frame >= 0 && frame < END, name);
      if (frame !== PICK) assert.ok(frame < silence[0] || frame > silence[1], name);
    }
  }
  const { at } = MOMENTS.keys;
  assert.ok(at.every((frame, i) => i === 0 || frame - at[i - 1] >= 6));
});
