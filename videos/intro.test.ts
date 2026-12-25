import assert from "node:assert/strict";
import { test } from "node:test";
import { appAt, cameraAt, windowTurn } from "./src/intro-space.ts";
import { END } from "./src/intro-time.ts";

test("the camera and the things of the intro film change their speed without a kink", () => {
  const values = { ...cameraAt(0), window: 0, turn: 0, aside: 0 };
  const at = (frame: number): typeof values => ({
    ...cameraAt(frame),
    window: windowTurn(frame),
    ...appAt(frame),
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
