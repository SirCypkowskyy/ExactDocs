// What happens in the film of the fourth video, and when: frames of the film, places in its window.
import { Timeline } from "./camera.ts";
import { timesOf } from "./scenes.ts";
import type { Mark, Step } from "./shell.tsx";

const { at, scene } = timesOf("connect-agent");
export const film = new Timeline();

// 1: the config on the account page, and the command that writes it with a token in it
film.show("libraries", 0).rest(0, 700, 470);
film.click("account", 50);
film.scroll("to-config", 88);
film.show("config", 134);
film.rest(at(1, "where") + 16, 690, 330);
film.rest(at(1, "sign") + 8, 730, 388);
export const shell = at(1, "We're") - 10;
const config = shell + 14;
/** The rows of `agent-config`: the command, the question for the password, the answer, the prompt. */
export const CONFIG: Step[] = [
  { at: config, rows: 5, typed: 118 },
  { at: at(1, "asks"), rows: 1 },
  { at: at(1, "chose") + 22, rows: 5, over: 6 },
];
film.keys(at(1, "asks") + 14, 12).sounds.push(["enter", at(1, "chose") + 10]);

// 2: the file in an editor, and the line that keeps it out of git
export const editor = scene(2);
export const ignored = at(2, "out") - 6;
export const token = at(2, "token") - 4;
film.keys(ignored, 9);

// 3: the tokens
film.cover(shell, scene(3));
film.show("tokens", scene(3)).rest(scene(3), 480, 470, true);
film.hover("last-used", at(3, "last"), 0.4);
film.hover("never", at(3, "ones"), 0.7);
film.click("menu", at(3, "needs") + 6);

// 4 to 6: the agent in its terminal
const ask = scene(4) + 62;
const enter = at(4, "too") + 24;
const [first, second] = [scene(6) + 8, at(6, "shows") + 20];
/** Until the second question; the answer is there before scene 7. */
const answer = scene(7) - 22;
const again = scene(9) + 14;
const queued = again + 124;
/** The rows of `agent-session`. */
export const SESSION: Step[] = [
  { at: scene(4) + 12, rows: 1, typed: 20 },
  { at: scene(4) + 46, rows: 1 },
  { at: ask, rows: 1, typed: at(4, "We") - ask - 26, on: true },
  { at: at(4, "We"), rows: 1, typed: 84 },
  { at: enter, rows: 16, over: 8 },
  { at: first, rows: 18, over: 8 }, // v1.3.0
  { at: first + 62, rows: 10, over: 8 },
  { at: second - 24, rows: 282, over: 24 },
  { at: second, rows: 18, over: 8 }, // v1.4.0
  { at: second + 50, rows: 10, over: 8 },
  { at: answer - 24, rows: 411, over: 24 },
  { at: answer, rows: 20, over: 50 },
  { at: scene(9), rows: 10 },
  { at: again, rows: 1, typed: 84 },
  { at: queued, rows: 6, over: 6 },
  { at: at(9, "server"), rows: 5, over: 5 },
  { at: at(9, "import"), rows: 5, over: 5 },
  { at: at(9, "import") + 34, rows: 3, over: 10 },
];
/** When the browser is over the terminal: GitHub, the app, the jobs. */
export const hub = at(7, "open");
export const article = at(8, "between") - 6;
export const jobs = at(9, "tool") + 4;
export const back = at(10, "answer") - 8;
export const end = scene(11);
const [now, then] = ["payments:1.3", "payments:1.4"];
export const MARKS: Mark[] = [
  { at: at(4, "check") + 6, to: scene(5), row: 3, text: "the file and commit" },
  { at: at(5, "everyday"), to: first, row: 5, text: "Acme Payments" },
  { at: at(5, "looks"), to: first, row: 12, text: "/sircypkowskyy/acme-payments" },
  { at: first + 22, to: second, row: 21, text: "v1.3.0" },
  { at: first + 76, to: second, row: 44, text: now },
  { at: second + 16, to: answer, row: 331, text: "v1.4.0" },
  { at: second + 64, to: answer, row: 354, text: then },
  { at: at(7, "commit"), to: hub, row: 779, text: "4c950dc86f0e80ed3d214a8aa73ff650339ff961" },
  { at: at(8, "Docker"), to: article, row: 774, text: now },
  { at: at(8, "different") - 6, to: article, row: 783, text: then },
  { at: queued + 14, to: jobs, row: 804, text: "queued" },
  { at: at(9, "import") + 8, to: jobs, row: 814, text: "succeeded" },
  { at: at(10, "new"), to: end, row: 817, text: "/acme/store/v2.2.0" },
];

// 7: the commit on GitHub
film.cover(scene(4), hub);
film.show("hub", hub).rest(hub, 930, 222, true);
film.scroll("hub-docker", at(7, "check") - 20);
film.rest(at(7, "yourself"), 820, 400);

// 8: the file has another name in the next version
film.cover(scene(8), article);
film.show("article", article).rest(article, 668, 176, true);
film.click("picker", at(8, "releases") + 16);
film.click("newer", at(8, "moved") + 4);
film.rest(at(8, "well") + 24, 668, 176);

// 9 and 10: the import in the app
film.cover(scene(9), jobs);
film.show("tools", jobs).rest(jobs, 420, 34, true);
film.click("jobs", at(9, "accounts") - 14, 0.3);
film.hover("via", at(9, "add"), 0.8, 0.9);
film.click("home", scene(10) + 16);
film.hover("new", at(10, "on") + 24, 0.8, 0.9);
film.cover(back, end);
