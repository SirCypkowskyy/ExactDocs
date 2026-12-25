// The real app in the promotional film: its version menu alone, which grows into the whole page, and
// the two parts that come out of the page with the answer. Places are CSS pixels of the recorded window.
import { Img, interpolateColors, staticFile, useCurrentFrame } from "remotion";
import { useLifts } from "./assets.ts";
import { MENU_PLAN, PAGE_PLAN, useDrawing } from "./intro-drawing.tsx";
import { HOVER } from "./intro-look.ts";
import { Cut, Edge, Hairline, Part, Picture, RASTER, Roll, Shadow, Stand } from "./intro-parts.tsx";
import { CODE_FRONT, CONTROL_FRONT, FRONT, PAGE, type Point } from "./intro-space.ts";
import { ANSWER, DARK, DROP, ease, fade, MENU, mix, OUT, TURN } from "./intro-time.ts";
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

/** The menu comes around its two numbers, which are there first. */
export const alone = (frame: number) => fade(frame, MENU + 72, 30);
/** The row under the pointer. */
const MARKED: Box = { x: 17.2, y: 151, width: 341.6, height: 36 };

/** The version in the control. */
const VERSION: Box = { x: 68, y: 74, width: 58, height: 24 };

/** How far the parts are out of the page. */
const outAt = (frame: number) => ease(frame, OUT, 112);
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
  const menuDrawing = useDrawing(MENU_PLAN, frame, MENU + 70, DOT);
  if (!lifts || frame > DARK + 110) return null;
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
  const there = alone(frame);
  /** It folds up into the control above it. */
  const closed = ease(frame, DROP + 66, 46);
  const [first, then] = [ease(frame, TURN, 40), ease(frame, ANSWER - 10, 50)];
  /** The window of the agents grows in front of it, and it sinks into the light of the ground. */
  const sinks = ease(frame, DARK + 6, 100);

  return (
    <Stand at={{ x: 0, y: 0, z: -1500 * sinks }}>
      {frame >= DROP - 2 && (
        <>
          <Shadow box={seen} high={260} dark={0.13 * grow * (1 - sinks)} />
          <Edge box={seen} deep={18} radius={radius} color="#d9d6cd" side="#cfccc2" />
          <Cut box={seen} radius={radius} style={{ background: "#fff" }}>
            <div
              style={{ position: "absolute", width: PAGE.width, height: 56, background: "#f3f2ef" }}
            />
            <Page file={file} out={out} parts={[picker, code]} />
            {sinks > 0 && (
              <div
                style={{
                  position: "absolute",
                  width: PAGE.width,
                  height: PAGE.height,
                  background: "#f6f5f2",
                  opacity: sinks,
                }}
              />
            )}
          </Cut>
        </>
      )}
      {out > 0.001 && frame < DARK + 60 && (
        <Part box={picker} at={pickerAt(frame)} radius={6} high={0.2 * FRONT * out}>
          <Picture file="v1.3.0" box={picker} />
          <div style={{ opacity: fade(frame, TURN, 22) }}>
            <Picture file="v1.4.0" box={picker} />
          </div>
          <Roll letters={CONTROL_LETTERS} box={picker} go={first} />
          {/* The light leaves the colour of the version here. It changes with it, before the command does. */}
          <div
            style={{
              position: "absolute",
              left: (VERSION.x - picker.x) * RASTER,
              top: (VERSION.y - picker.y) * RASTER,
              width: VERSION.width * RASTER * ease(frame, OUT + 44, 60),
              height: VERSION.height * RASTER,
              borderRadius: 5 * RASTER,
              background: interpolateColors(first, [0, 1], [HOVER, "#d2eedc"]),
              mixBlendMode: "multiply",
            }}
          />
        </Part>
      )}
      {out > 0.001 && frame < DARK && (
        <Part box={code} at={codeAt(frame)} radius={8} high={0.2 * FRONT * out}>
          <Picture file={then < 0.5 ? "v1.3.0" : "v1.4.0"} box={code} />
          <Hairline />
          <Roll letters={CODE_LETTERS} box={code} go={then} />
        </Part>
      )}
      {closed < 0.99 && frame > MENU + 68 && (
        <Part
          box={{ ...menu, height: menu.height * (1 - closed) }}
          at={{ x: menu.x, y: menu.y - 6 * closed, z: MENU_HIGH }}
          radius={8}
          high={60 * there}
          // Not quite 1: without its own layer it was missing in one frame.
          opacity={0.9999 * there * Math.min(1, 8 * (1 - closed))}
        >
          <div style={{ position: "absolute", inset: 0, background: "#fff" }} />
          <div
            style={{
              position: "absolute",
              left: (MARKED.x - menu.x) * RASTER,
              top: (MARKED.y - menu.y) * RASTER,
              width: MARKED.width * RASTER,
              height: MARKED.height * RASTER,
              borderRadius: 6 * RASTER,
              background: HOVER,
            }}
          />
          <div style={{ position: "absolute", inset: 0, maskImage: menuDrawing.mask }}>
            <Picture file="menu-hover" box={menu} />
          </div>
          {menuDrawing.drawing}
        </Part>
      )}
    </Stand>
  );
}

/** The page itself. While its parts are out it is out of focus and paler, in one picture: a sharp one
 * under a soft one gives every word a halo. */
function Page(props: { file: string; out: number; parts: Box[] }) {
  const { file, out, parts } = props;
  const { mask, surface, drawing } = useDrawing(PAGE_PLAN, useCurrentFrame(), DROP, DOT);
  if (out <= 0.001) {
    const { width, height } = PAGE;
    const large = { width: width * RASTER, height: height * RASTER };
    return (
      <div style={{ ...large, transformOrigin: "0 0", transform: `scale(${1 / RASTER})` }}>
        {surface}
        <div style={{ ...large, position: "absolute", overflow: "hidden", maskImage: mask }}>
          <Picture file={file} box={{ ...PAGE, x: 0, y: 0 }} />
        </div>
        {drawing}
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
        {/* The chosen article is yellow, which is the colour of a version from here on. */}
        <div
          style={{
            position: "absolute",
            left: 41,
            top: 406,
            width: 320,
            height: 44,
            background: "#fff",
            opacity: out,
          }}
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
      <div
        style={{
          position: "absolute",
          width: PAGE.width,
          height: PAGE.height,
          background: "#f8f7f4",
          opacity: 0.62 * out,
        }}
      />
    </>
  );
}
