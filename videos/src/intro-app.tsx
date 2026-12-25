// The real app in the promotional film: its version menu alone, which grows into the whole page, and
// the two parts that come out of the page with the answer. Places are CSS pixels of the recorded window.
import type { ReactNode } from "react";
import { interpolateColors, useCurrentFrame } from "remotion";
import { useLifts } from "./assets.ts";
import { MENU_PLAN, PAGE_PLAN, useDrawing } from "./intro-drawing.tsx";
import { HOVER } from "./intro-look.ts";
import {
  Cut,
  Edge,
  Hairline,
  PAPER,
  Part,
  Picture,
  RASTER,
  Roll,
  Shadow,
  Stand,
} from "./intro-parts.tsx";
import { FRONT, PAGE, type Point, seenAt } from "./intro-space.ts";
import { ANSWER, CONFIG, DARK, DROP, ease, fade, MENU, mix, OUT } from "./intro-time.ts";
import { Title } from "./intro-title.tsx";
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
export const alone = (frame: number) => fade(frame, MENU + 22, 18);
/** The row under the pointer. */
const MARKED: Box = { x: 17.2, y: 151, width: 341.6, height: 36 };

/** The version in the control. */
const VERSION: Box = { x: 68, y: 74, width: 58, height: 24 };
const CONTROL_FRONT = seenAt(186, 176);
const CODE_FRONT = seenAt(186, 640);
/** The config has the place of both. */
const CONFIG_FRONT = seenAt(133, 420);
/** The control changes first, and the command follows. */
const first = (frame: number) => ease(frame, ANSWER - 20, 30);
const then = (frame: number) => ease(frame, ANSWER, 36);
/** How far the config is in the place of the command. */
const configured = (frame: number) => ease(frame, CONFIG, 44);

/** How far the parts are out of the page. */
const outAt = (frame: number) => ease(frame, OUT, 84);
const between = (from: Point, to: Point, go: number): Point => ({
  x: mix(from.x, to.x, go),
  y: mix(from.y, to.y, go),
  z: mix(from.z, to.z, go),
});
const PICKER_HOME: Point = { x: 41, y: 68, z: 0 };
const pickerAt = (frame: number) => ({
  ...between(PICKER_HOME, CONTROL_FRONT, outAt(frame)),
  ...(frame > CONFIG && { y: CONTROL_FRONT.y - 160 * ease(frame, CONFIG - 6, 44) }),
});
/** The dot of the version control. */
export function controlAt(frame: number): Point {
  const { x, y, z } = pickerAt(frame);
  return { x: x + 19, y: y + 18, z };
}
const CODE_HOME: Point = { x: 417, y: 390.234375, z: 0 };
const codeAt = (frame: number) =>
  between(between(CODE_HOME, CODE_FRONT, outAt(frame)), CONFIG_FRONT, configured(frame));
/** The block on the page, in its own size and place. */
export function blockAt(frame: number, code: Box, config: Box) {
  const go = configured(frame);
  return {
    at: codeAt(frame),
    width: mix(code.width, config.width, go),
    height: mix(code.height, config.height, go),
  };
}
/** The version in the command, on the page. */
export function digitsAt(frame: number): Point {
  const { x, y, z } = codeAt(frame);
  return { x: x + DIGITS.x, y: y + DIGITS.y, z };
}

export function App() {
  const frame = useCurrentFrame();
  const lifts = useLifts("intro-light");
  const menuDrawing = useDrawing(MENU_PLAN, frame, MENU + 20, DOT, 1.7);
  if (!lifts || frame > DARK + 60) return null;
  const { picker, code } = lifts["v1.3.0"];
  const { menu } = lifts["menu-hover"];
  const { config } = lifts.config;

  const grow = ease(frame, DROP, 84);
  const out = outAt(frame);
  /** What of the page is there: the menu's place, and then all of it. */
  const seen: Box = {
    x: mix(menu.x, 0, grow),
    y: mix(menu.y, 0, grow),
    width: mix(menu.width, PAGE.width, grow),
    height: mix(menu.height, PAGE.height, grow),
  };
  const there = alone(frame);
  /** It folds up into the control above it. */
  const closed = ease(frame, DROP + 40, 38);
  /** The page goes down and away when its two parts have left it. */
  const leaves = ease(frame, OUT + 4, 96);
  const block = blockAt(frame, code, config);
  const swap = configured(frame);
  const turn = then(frame);

  return (
    <>
      {frame >= DROP - 2 && leaves < 0.995 && (
        <Stand at={{ x: 0, y: 1500 * leaves, z: -500 * leaves }}>
          <Shadow box={seen} high={260} dark={0.16 * grow} />
          <Edge box={seen} deep={18} radius={12} color="#d9d6cd" side="#cfccc2" />
          <Cut box={seen} radius={12} style={{ background: "#fff" }}>
            <div
              style={{ position: "absolute", width: PAGE.width, height: 56, background: "#f3f2ef" }}
            />
            <Page parts={out > 0.001 ? [picker, code] : []} />
          </Cut>
        </Stand>
      )}
      <Title />
      {out > 0.001 && swap < 0.99 && (
        <Part box={picker} at={pickerAt(frame)} radius={6} high={0.12 * FRONT * out}>
          <Picture file="v1.3.0" box={picker} />
          <div style={{ opacity: fade(frame, ANSWER - 20, 16) }}>
            <Picture file="v1.4.0" box={picker} />
          </div>
          <Roll letters={CONTROL_LETTERS} box={picker} go={first(frame)} />
          {/* The light leaves the colour of the version here. It changes before the command does. */}
          <div
            style={{
              position: "absolute",
              left: (VERSION.x - picker.x) * RASTER,
              top: (VERSION.y - picker.y) * RASTER,
              width: VERSION.width * RASTER * ease(frame, OUT + 26, 44),
              height: VERSION.height * RASTER,
              borderRadius: 5 * RASTER,
              background: interpolateColors(first(frame), [0, 1], ["#f9dc8b", "#bde6cb"]),
              mixBlendMode: "multiply",
            }}
          />
        </Part>
      )}
      {out > 0.001 && (
        <Part
          box={{ ...code, width: block.width, height: block.height }}
          at={block.at}
          radius={8}
          high={0.12 * FRONT * out}
        >
          <div style={{ position: "absolute", inset: 0, background: PAPER }} />
          {swap < 0.998 && (
            <Shifted by={-swap * block.height} box={code}>
              <Picture file={turn < 0.5 ? "v1.3.0" : "v1.4.0"} box={code} />
              <Hairline />
              <Roll letters={CODE_LETTERS} box={code} go={turn} />
            </Shifted>
          )}
          {swap > 0.002 && (
            <Shifted by={(1 - swap) * block.height} box={config}>
              <Picture file="config" box={config} />
            </Shifted>
          )}
        </Part>
      )}
      {closed < 0.99 && frame > MENU + 20 && (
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
    </>
  );
}

/** The old content of the block goes up and out of it, and the new one comes after it. Only what is
 * inside of its own round box is taken from the page. */
const Shifted = (props: { by: number; box: Box; children: ReactNode }) => (
  <div
    style={{
      position: "absolute",
      left: 0,
      top: 0,
      width: props.box.width * RASTER,
      height: props.box.height * RASTER,
      clipPath: `inset(${RASTER}px round ${8 * RASTER}px)`,
      translate: `0 ${props.by * RASTER}px`,
    }}
  >
    {props.children}
  </div>
);

/** The page, which draws itself. Its parts are not in it while they are in front of it. */
function Page({ parts }: { parts: Box[] }) {
  const { mask, surface, drawing } = useDrawing(PAGE_PLAN, useCurrentFrame(), DROP, DOT, 1.4);
  const { width, height } = PAGE;
  const large = { width: width * RASTER, height: height * RASTER };
  return (
    <div style={{ ...large, transformOrigin: "0 0", transform: `scale(${1 / RASTER})` }}>
      {surface}
      <div style={{ ...large, position: "absolute", overflow: "hidden", maskImage: mask }}>
        <Picture file="v1.3.0" box={{ ...PAGE, x: 0, y: 0 }} />
      </div>
      {drawing}
      {parts.map((box) => (
        <div
          key={box.x}
          style={{
            position: "absolute",
            left: (box.x - 1) * RASTER,
            top: (box.y - 1) * RASTER,
            width: (box.width + 2) * RASTER,
            height: (box.height + 2) * RASTER,
            background: "#fff",
          }}
        />
      ))}
    </div>
  );
}
