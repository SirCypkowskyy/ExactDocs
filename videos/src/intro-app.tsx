// The real app in the promotional film: its version menu alone, which grows into the whole page, and
// the two parts that come out of the page with the answer. Places are CSS pixels of the recorded window.
import { Img, staticFile, useCurrentFrame } from "remotion";
import { useLifts } from "./assets.ts";
import { Edge, Part, Picture, RASTER, Roll, Shadow, Stand } from "./intro-parts.tsx";
import { appAt, CODE_FRONT, CONTROL_FRONT, FRONT, PAGE, type Point } from "./intro-space.ts";
import { ANSWER, AWAY, BACK, DROP, ease, fade, MENU, mix, OUT, PICK, TURN } from "./intro-time.ts";
import type { Box } from "./recording.ts";

/** The menu is this high above the page. */
const MENU_HIGH = 14;
/** The two versions of the menu: the ring of v1.4.0, and the dot of v1.3.0. */
export const RING: Point = { x: 33, y: 133, z: MENU_HIGH };
export const DOT: Point = { x: 33, y: 169, z: MENU_HIGH };
/** The version in the command, from the corner of the code block. */
const DIGITS = { x: 536.6, y: 71.8 };
/** The last letter of the two commands, and the letter of the control that is another in v1.4.0. */
const CODE_LETTERS: Box[] = [
  { x: 814.8, y: 429, width: 8.6, height: 20 },
  { x: 957.8, y: 452, width: 8.6, height: 20 },
];
const CONTROL_LETTERS: Box[] = [{ x: 97.2, y: 77, width: 8, height: 18 }];

/** How far the parts are out of the page. */
const outAt = (frame: number) => ease(frame, OUT, 112) - ease(frame, BACK, 112);
const between = (from: Point, to: Point, go: number): Point => ({
  x: mix(from.x, to.x, go),
  y: mix(from.y, to.y, go),
  z: mix(from.z, to.z, go),
});
const PICKER_HOME: Point = { x: 41, y: 68, z: 0 };
const pickerAt = (frame: number) => between(PICKER_HOME, CONTROL_FRONT, outAt(frame));
/** The dot of the version control. */
export function controlAt(frame: number): Point {
  const { x, y, z } = pickerAt(frame);
  return { x: x + 19, y: y + 18, z };
}
const CODE_HOME: Point = { x: 417, y: 390.234375, z: 0 };
const codeAt = (frame: number) => between(CODE_HOME, CODE_FRONT, outAt(frame));
/** The version in the command, on the page. */
export function digitsAt(frame: number): Point {
  const { x, y, z } = codeAt(frame);
  return { x: x + DIGITS.x, y: y + DIGITS.y, z };
}

export function App() {
  const frame = useCurrentFrame();
  const lifts = useLifts("intro-light");
  if (!lifts || frame > AWAY + 130) return null;
  const { picker, code } = lifts["v1.3.0"];
  const { menu } = lifts["menu-hover"];
  const file = frame < ANSWER ? "v1.3.0" : "v1.4.0";

  const grow = ease(frame, DROP, 116);
  const out = outAt(frame);
  /** What of the page is there: the menu's place, and then all of it. */
  const seen: Box = {
    x: mix(menu.x, 0, grow),
    y: mix(menu.y, 0, grow),
    width: mix(menu.width, PAGE.width, grow),
    height: mix(menu.height, PAGE.height, grow),
  };
  const radius = 12;
  /** The menu comes around its two numbers, which are there first. */
  const alone = fade(frame, MENU + 72, 30);
  /** It folds up into the control above it. */
  const closed = ease(frame, DROP + 66, 46);
  const [first, then] = [ease(frame, TURN, 40), ease(frame, ANSWER - 10, 50)];
  const { turn, aside } = appAt(frame);

  return (
    <Stand at={{ x: aside, y: 0, z: 0 }} turn={turn}>
      {frame >= DROP - 2 && (
        <>
          <Shadow box={seen} high={260} dark={0.13 * grow} />
          <Edge box={seen} deep={18} radius={radius} color="#d9d6cd" side="#cfccc2" />
          <div
            style={{
              position: "absolute",
              width: PAGE.width,
              height: PAGE.height,
              // A box that grows goes from pixel to pixel, and the words in it too.
              clipPath: `inset(${seen.y}px ${PAGE.width - seen.x - seen.width}px ${PAGE.height - seen.y - seen.height}px ${seen.x}px round ${radius}px)`,
              background: "#fbfaf8",
            }}
          >
            <Page file={file} out={out} parts={[picker, code]} />
          </div>
        </>
      )}
      {out > 0.001 && (
        <>
          <Part box={picker} at={pickerAt(frame)} radius={6} high={0.2 * FRONT * out}>
            <Picture file="v1.3.0" box={picker} />
            <div style={{ opacity: fade(frame, TURN, 22) }}>
              <Picture file="v1.4.0" box={picker} />
            </div>
            <Roll letters={CONTROL_LETTERS} box={picker} go={first} />
          </Part>
          <Part box={code} at={codeAt(frame)} radius={8} high={0.2 * FRONT * out}>
            <Picture file={then < 0.5 ? "v1.3.0" : "v1.4.0"} box={code} />
            {/* The edges of the scroll area leave a hairline there, which shows at this size. */}
            <div
              style={{
                position: "absolute",
                top: 33.5 * RASTER,
                width: "100%",
                height: 4 * RASTER,
                background: "#f7f6f4",
              }}
            />
            <Roll letters={CODE_LETTERS} box={code} go={then} />
          </Part>
        </>
      )}
      {closed < 0.99 && frame > MENU + 68 && (
        <Part
          box={{ ...menu, height: menu.height * (1 - closed) }}
          at={{ x: menu.x, y: menu.y - 6 * closed, z: MENU_HIGH }}
          radius={8}
          high={60 * alone}
          opacity={alone * Math.min(1, 8 * (1 - closed))}
        >
          <Picture file="menu" box={menu} />
          {/* The app's own mark of the row under the pointer comes out of the light. */}
          <div
            style={{
              position: "absolute",
              inset: 0,
              clipPath: `circle(${360 * RASTER * ease(frame, PICK - 8, 60)}px at ${(DOT.x - menu.x) * RASTER}px ${(DOT.y - menu.y) * RASTER}px)`,
            }}
          >
            <Picture file="menu-hover" box={menu} />
          </div>
        </Part>
      )}
    </Stand>
  );
}

/** The page itself. While its parts are out it is out of focus and paler, in one picture: a sharp one
 * under a soft one gives every word a halo. */
function Page(props: { file: string; out: number; parts: Box[] }) {
  const { file, out, parts } = props;
  if (out <= 0.001) {
    return (
      <div style={{ transformOrigin: "0 0", transform: `scale(${1 / RASTER})` }}>
        <Picture file={file} box={{ ...PAGE, x: 0, y: 0 }} />
      </div>
    );
  }
  return (
    <>
      <div style={{ filter: `blur(${9 * out}px)`, width: PAGE.width, height: PAGE.height }}>
        <Img
          src={staticFile(`films/intro-light/${file}.png`)}
          style={{ position: "absolute", width: PAGE.width, maxWidth: "none" }}
        />
        {/* The parts are not in the page while they are out of it. */}
        {parts.map((box) => (
          <div
            key={box.x}
            style={{
              position: "absolute",
              left: box.x - 1,
              top: box.y - 1,
              width: box.width + 2,
              height: box.height + 2,
              background: "#fff",
            }}
          />
        ))}
      </div>
      <div style={{ position: "absolute", inset: 0, background: "#f8f7f4", opacity: 0.62 * out }} />
    </>
  );
}
