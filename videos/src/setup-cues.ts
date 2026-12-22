// What happens in the film of the first video, and when: frames of the film, places in its window.
import { Timeline } from "./camera.ts";
import { timesOf } from "./scenes.ts";
import type { Step } from "./shell.tsx";

const { at, scene } = timesOf("setup");
export const film = new Timeline();

// 1: the line in the README, and the same command in a terminal
film.show("readme", 0).rest(0, 700, 420);
const line = at(1, "Docker") + 4;
film.rest(line - 8, 330, 194);
for (const click of [line, line + 8, line + 16]) film.sounds.push(["click", click]);
film.show("selected", line + 16).rest(line + 74, 560, 262);
export const terminal = at(1, "install") + 26;
const run = terminal + 26;
const rm = scene(2) + 8;
const recalled = rm + 96;
/** The rows of the recorded terminal: `docker run` and its answer, `docker rm` and its answer, and
 * the first command once more, which the shell remembers. */
export const STEPS: Step[] = [
  { at: run, rows: 5, typed: 150 },
  { at: run + 172, rows: 1 },
  { at: rm, rows: 1, typed: 54 },
  { at: rm + 74, rows: 1 },
  { at: recalled, rows: 2 },
  { at: recalled + 46, rows: 2 },
];
film.sounds.push(["key-2", recalled], ["enter", recalled + 26]);
/** The second half of scene 2: the container is gone, its data isn't. */
export const left = recalled + 78;
/** When the new container is there. */
export const again = at(2, "stays");
film.cover(terminal, scene(3));

// 3 and 4: the admin
film.show("first-visit", scene(3)).rest(scene(3), 860, 330, true);
film.click("user", at(3, "right"), 0.9);
film.type("maya", at(3, "if"), 4);
film.click("password", at(3, "people"), 0.9);
film.type("typed", at(3, "reach"), 33);
film.click("repeat", at(4, "own"), 0.9);
film.type("repeated", at(4, "server") + 24, 2);
film.click("creating", at(4, "again") + 8);
film.show("libraries", at(4, "when"));
film.rest(at(4, "connect") + 34, 700, 480);

// 5 and 6: nothing to read yet
film.hover("none", at(5, "list") + 4, 1.15, 0.8);
film.rest(at(5, "still") + 10, 470, 300);
film.rest(at(6, "read") + 14, 306, 40);
film.click("add", at(6, "add"));
film.rest(at(6, "repository") + 48, 860, 314);
