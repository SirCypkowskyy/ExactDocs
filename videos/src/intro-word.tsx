// The logo as the light draws it on the bright ground: the outline of the mole, and his name, which
// comes from the command. It is in the place of the logo itself, which is behind the ground.
import { useCurrentFrame } from "remotion";
import { Frame } from "./intro-letters.tsx";
import { INK, LAMP } from "./intro-look.ts";
import { ease, MOVES, mix } from "./intro-time.ts";
import { LOCKUP } from "./lockup.ts";
import { headlamp, type Place } from "./logo.tsx";

export const MOLE: Place = { x: 410, y: 389, width: 1100 };
/** From the units of the logo to the frame. */
const SCALE = MOLE.width / 724;
const inFrame = (x: number, y: number) => ({
  x: MOLE.x + (x - 56) * SCALE,
  y: MOLE.y + (y - 50) * SCALE,
});

const BASE = 198;
/** The letters of the logo: how many closed curves each has, and its middle. */
const LETTERS = [
  [4, 245.2],
  [1, 307.4],
  [2, 367.3],
  [1, 432.5],
  [1, 476.9],
  [2, 537.5],
  [2, 607.7],
  [1, 674.3],
  [1, 736.3],
] as const;
/** In this size the small letters of the command are as high as the ones of the logo. */
export const NAME_SIZE = (66.7 * SCALE) / 0.55;
const curves = /d="([^"]*)"/.exec(LOCKUP.WORD)?.[1].match(/M[^M]*/g) ?? [];
const shapes = LETTERS.map(([count], i) => {
  const before = LETTERS.slice(0, i).reduce((sum, [n]) => sum + n, 0);
  return curves.slice(before, before + count).join("");
});
/** The middle and the foot of each letter of the name. */
export const letterPlaces = LETTERS.map(([, middle]) => inFrame(middle, BASE));

/** One letter of the logo, with its middle and its foot at x, y, as large as a letter of `size`. */
export const LogoLetter = (props: {
  i: number;
  x: number;
  y: number;
  size: number;
  opacity: number;
}) => {
  const { i, x, y, size, opacity } = props;
  const scale = (SCALE * size) / NAME_SIZE;
  return (
    <path
      d={shapes[i]}
      fill={INK}
      opacity={opacity}
      transform={`translate(${x} ${y}) scale(${scale}) translate(${-LETTERS[i][1]} ${-BASE})`}
    />
  );
};

type Spot = readonly [x: number, y: number];
/** Half of his outline, from his left foot to the top of his head: two curves of the logo. */
const SIDE: readonly (readonly [Spot, Spot, Spot, Spot])[] = [
  [
    [76, 226],
    [66, 180],
    [72, 128],
    [94, 98],
  ],
  [
    [94, 98],
    [104, 84],
    [116, 76],
    [128, 76],
  ],
];
const spots = SIDE.flatMap(([a, b, c, d]) =>
  Array.from({ length: 41 }, (_, i) => {
    const t = i / 40;
    const at = (k: 0 | 1) =>
      (1 - t) ** 3 * a[k] +
      3 * (1 - t) ** 2 * t * b[k] +
      3 * (1 - t) * t ** 2 * c[k] +
      t ** 3 * d[k];
    return [at(0), at(1)] as const;
  }),
);
/** How long the way is up to each of the spots. */
const lengths: number[] = [];
for (const [i, [x, y]] of spots.entries()) {
  const [fromX, fromY] = spots[i - 1] ?? [x, y];
  lengths.push((lengths[i - 1] ?? 0) + Math.hypot(x - fromX, y - fromY));
}

/** Where the light is on its way up his side, after `part` of it. */
function penAt(way: number) {
  const far = way * lengths[lengths.length - 1];
  const i = Math.max(
    1,
    lengths.findIndex((length) => length >= far),
  );
  const part = (far - lengths[i - 1]) / (lengths[i] - lengths[i - 1] || 1);
  return inFrame(mix(spots[i - 1][0], spots[i][0], part), mix(spots[i - 1][1], spots[i][1], part));
}

/** The page he holds, which is a little turned. */
const PAPER = "M100 160h56a6 6 0 0 1 6 6v38a6 6 0 0 1-6 6h-56a6 6 0 0 1-6-6v-38a6 6 0 0 1 6-6z";
/** His other lines, and when they come after the light has begun, as a part of the whole time. */
const LINES: [path: string, after: number][] = [
  ["M76 226H180C190 180 184 128 162 98C152 84 140 76 128 76", 0],
  ["M90 222c-16 2-26 10-22 17 12 3 26-3 32-11z", 0.14],
  ["M166 222c16 2 26 10 22 17-12 3-26-3-32-11z", 0.2],
  [PAPER, 0.26],
  ["M84 176c2-12 18-14 24-4 2 6-2 12-8 12-8 0-16-2-16-8z", 0.32],
  ["M172 176c-2-12-18-14-24-4-2 6 2 12 8 12 8 0 16-2 16-8z", 0.36],
];

export function DrawnMole() {
  const frame = useCurrentFrame();
  const [from, length] = MOVES.mole;
  const drawn = (after: number) => ease(frame, from + after * length, 0.62 * length);
  const up = drawn(0);
  if (frame <= from) return null;
  // The light draws his side, and stays as his lamp.
  const [pen, home] = [penAt(up), headlamp(MOLE)];
  const lands = ease(frame, from + 0.45 * length, 0.5 * length);
  const line = (path: string, go: number, key: string) => (
    <path
      key={key}
      d={path}
      transform={path === PAPER ? "rotate(-3 128 185)" : undefined}
      pathLength={1}
      strokeDasharray="1 1.1"
      strokeDashoffset={1 - go}
      opacity={go > 0.002 ? 1 : 0}
    />
  );
  return (
    <Frame>
      <g
        transform={`translate(${MOLE.x} ${MOLE.y}) scale(${SCALE}) translate(-56 -50)`}
        fill="none"
        stroke={INK}
        strokeWidth={7}
        strokeLinejoin="round"
        strokeLinecap="round"
      >
        {line("M76 226C66 180 72 128 94 98C104 84 116 76 128 76", up, "side")}
        {LINES.map(([path, after]) => line(path, drawn(after), path))}
      </g>
      <circle
        cx={mix(pen.x, home.x, lands)}
        cy={mix(pen.y, home.y, lands)}
        r={mix(10, 22, lands)}
        fill={LAMP}
      />
    </Frame>
  );
}
