// When things happen in the promotional film (#1180), in frames, and how things move in it.
import { interpolate } from "remotion";

/** "Night Owl" has 129 beats a minute, and four of them in a bar. */
const BEAT = 3600 / 129;
/** The music comes back here, after half a second of silence. */
export const DROP = Math.round(24 * BEAT);
/** Beat `count` after the drop. */
const beat = (count: number) => Math.round((24 + count) * BEAT);
/** The first of the four last notes, and the last one. */
export const HOME = beat(80);
export const LAST = beat(92);
export const END = LAST + 54;

type Row = readonly [at: number, length: number, what: string];
/** Every move of the film: its first frame, how long it takes, and what is seen. One thing moves at a
 * time, or two that belong together (intro.test.ts). Nothing else in the film moves. */
export const MOVES = {
  paw: [0, 46, "the mole takes his paw off the lamp he has just turned on"],
  name: [6, 38, "his light goes over the name"],
  purpose: [48, 30, "the line under the name rises"],
  lamp: [134, 44, "the lamp's light opens to the bright ground"],

  one: [172, 26, "One question."],
  two: [202, 26, "Two versions."],
  chipOne: [244, 24, "the chip v1.3.0 opens"],
  chipTwo: [276, 32, "a second chip comes out of it: 3 rolls to 4, gold turns green"],
  saidOut: [334, 22, "both lines leave"],
  asks: [372, 84, "the question is typed around the chips"],
  askedOut: [530, 20, "the words of the question leave"],
  rows: [562, 44, "both chips become the rows of the menu"],
  menu: [606, 18, "the app's menu is drawn around them"],
  pick: [DROP - 44, 18, "the gold of v1.3.0 fills its row"],

  page: [DROP, 84, "the menu grows into the page, which turns a little"],
  draws: [DROP, 78, "the page draws itself"],
  folds: [DROP + 86, 26, "the menu folds into the control above it"],
  drift: [DROP + 114, 76, "the page turns on, slowly"],
  out: [DROP + 194, 60, "the control and the command come out of the page"],
  leaves: [DROP + 198, 62, "the page goes down and away"],
  mark: [DROP + 264, 20, "1.3 is marked in both"],
  control: [beat(11), 24, "3 rolls to 4 in the control"],
  green: [beat(11) + 30, 42, "green fills the frame from the control"],
  digits: [beat(11) + 6, 26, "3 rolls to 4 in the command"],
  controlOut: [beat(15), 28, "the control goes, and the green goes back into it"],
  config: [beat(16) + 12, 30, "the command gives way to the config"],
  connect: [beat(17) + 18, 24, "Connect your agent."],
  url: [beat(18) + 18, 20, "the line with the address is lit"],

  ground: [beat(22) + 16, 34, "that light grows into the ground of the terminals"],
  window: [beat(23) + 30, 34, "the window comes nearer, whole"],
  claude: [beat(25) + 10, 18, "claude is typed, and starts"],
  claudeAsks: [beat(28) + 18, 140, "the question is typed"],
  claudeCalls: [beat(35) + 2, 124, "Claude Code calls ExactDocs three times"],
  claudeScroll: [beat(39) + 20, 46, "the window goes down to the answer"],
  claudeLabels: [beat(41) + 14, 18, "a chip and a bracket for each version"],
  claudeOlder: [beat(42) + 6, 14, "the light is on 1.3"],
  claudeNewer: [beat(45) + 14, 14, "the light goes to 1.4"],
  claudeLabelsOut: [beat(49) - 6, 16, "chips and brackets go"],
  turns: [beat(52) - 70, 100, "the window turns round to Codex"],
  codexAsks: [beat(53) + 2, 58, "the question is typed"],
  codexCalls: [beat(55) + 16, 34, "Codex calls ExactDocs for both versions"],
  refOlder: [beat(57) + 4, 16, "a chip at the ref of the first call"],
  refNewer: [beat(58) + 12, 16, "a chip at the ref of the second call"],
  refsOut: [beat(60) + 10, 14, "both chips go"],
  codexScroll: [beat(61), 46, "the answer comes, and the window follows it"],
  codexLabels: [beat(62) + 22, 18, "a chip and a bracket for each version"],
  codexOlder: [beat(63) + 14, 14, "the light is on 1.3"],
  codexNewer: [beat(66) - 2, 14, "the light goes to 1.4"],
  codexLabelsOut: [beat(68) - 10, 14, "chips and brackets go"],

  closes: [beat(68) + 6, 36, "the window closes to a full stop"],
  yours: [beat(69) + 16, 24, "Your version."],
  word1: [beat(71) - 12, 24, "Word"],
  word2: [beat(72) - 12, 24, "for"],
  word3: [beat(73) - 12, 24, "word."],
  under: [beat(74) - 8, 24, "a line is drawn under them"],
  opens: [beat(76) - 24, 34, "that line opens to the bright ground"],
  command: [beat(77) - 14, 44, "uvx exactdocs serve is typed"],
  takes: [HOME - 12, 26, "the cursor takes what is not the name"],
  lands: [HOME + 18, 42, "the name goes to its place"],
  mole: [HOME + 64, 60, "the light draws the mole"],
  night: [beat(84) + 14, 48, "the bright ground goes back into his lamp"],
  address: [beat(86) + 8, 28, "the address"],
  waves: [beat(87) + 14, 84, "he waves"],
} as const satisfies Record<string, Row>;
export type Move = keyof typeof MOVES;

/** The frame a move begins, and the one it is over. */
export const at = (name: Move) => MOVES[name][0];
export const over = (name: Move) => MOVES[name][0] + MOVES[name][1];

const clamp = { extrapolateLeft: "clamp", extrapolateRight: "clamp" } as const;

/** 0 to 1 from frame `at`: it starts and lands softly, and has 99.8% of the way after `length`
 * frames. It is the answer of two springs in a row, without a bounce, so its speed has no kinks. */
export function ease(frame: number, at: number, length: number): number {
  const time = Math.max(0, (12 * (frame - at)) / length);
  return 1 - (1 + time + time ** 2 / 2 + time ** 3 / 6) * Math.exp(-time);
}
/** How far a move is. It ends on its last frame: what is left by then is not seen. */
export const go = (frame: number, name: Move) =>
  frame >= over(name) + 4 ? 1 : ease(frame, MOVES[name][0], MOVES[name][1]);
/** The same for the `i`th of `count` things that go one after the other within one move. */
export function goes(frame: number, name: Move, i: number, count: number) {
  const [from, length] = MOVES[name];
  const late = count > 1 ? (0.35 * length * i) / (count - 1) : 0;
  return ease(frame, from + late, 0.65 * length);
}

/** For what only appears or goes. */
export const fade = (frame: number, at: number, length: number) =>
  interpolate(frame, [at, at + length], [0, 1], clamp);

export const mix = (from: number, to: number, part: number) => from + (to - from) * part;
export const within = (value: number) => Math.min(1, Math.max(0, value));
