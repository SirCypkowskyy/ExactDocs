// The real app in the promotional film: its version menu alone, which grows into the whole page, and
// the two parts that come out of the page with the answer, and the config that connects an agent. Places are CSS pixels of the recorded window.
import type { ReactNode } from "react";
import { interpolateColors, useCurrentFrame } from "remotion";
import { useLifts } from "./assets.ts";
import { MENU_PLAN, PAGE_PLAN, useDrawing } from "./intro-drawing.tsx";
import { Frame, Rolling } from "./intro-letters.tsx";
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
import { FRONT, NEAR, PAGE, type Point, seenAt } from "./intro-space.ts";
import { at, fade, go, goes, mix, over } from "./intro-time.ts";
import type { Box } from "./recording.ts";

/** The menu is this high above the page. */
const MENU_HIGH = 14;
/** The two versions of the menu: the ring of v1.4.0, and the dot of v1.3.0. */
export const RING: Point = { x: 33, y: 133, z: MENU_HIGH };
export const DOT: Point = { x: 33, y: 169, z: MENU_HIGH };
/** The version in the command, from the corner of the code block. */
const DIGITS: Box = { x: 521.6, y: 61, width: 30, height: 22 };
/** The last letter of the two commands, and the letter of the control that is another in v1.4.0. */
const CODE_LETTERS: Box[] = [
  { x: 814.8, y: 429, width: 8.6, height: 20 },
  { x: 957.8, y: 452, width: 8.6, height: 20 },
];
const CONTROL_LETTERS: Box[] = [{ x: 97.2, y: 77, width: 8, height: 18 }];

/** The row under the pointer. */
export const MARKED: Box = { x: 17.2, y: 151, width: 341.6, height: 36 };

/** The version in the control. */
const VERSION: Box = { x: 68, y: 74, width: 58, height: 24 };
const CONTROL_FRONT = seenAt(186, 330);
const CODE_FRONT = seenAt(186, 490);
/** The config has the place of both, under what is said about it. */
const CONFIG_FRONT = seenAt(133, 410);
/** The line of the config with the address, from the corner of its block. */
const ADDRESS: Box = { x: 52, y: 90, width: 286, height: 21 };

const between = (from: Point, to: Point, part: number): Point => ({
  x: mix(from.x, to.x, part),
  y: mix(from.y, to.y, part),
  z: mix(from.z, to.z, part),
});
const PICKER_HOME: Point = { x: 41, y: 68, z: 0 };
const pickerAt = (frame: number) => {
  const { x, y, z } = between(PICKER_HOME, CONTROL_FRONT, go(frame, "out"));
  return { x, y: y - 220 * go(frame, "controlOut"), z };
};
/** The dot of the version control. */
export function controlAt(frame: number): Point {
  const { x, y, z } = pickerAt(frame);
  return { x: x + 19, y: y + 18, z };
}
const CODE_HOME: Point = { x: 417, y: 390.234375, z: 0 };
const codeAt = (frame: number) =>
  between(between(CODE_HOME, CODE_FRONT, go(frame, "out")), CONFIG_FRONT, go(frame, "config"));
/** The line with the address, where it is on the page. */
export const ADDRESSED = {
  ...ADDRESS,
  x: CONFIG_FRONT.x + ADDRESS.x,
  y: CONFIG_FRONT.y + ADDRESS.y,
  z: CONFIG_FRONT.z,
};
export const LIT = "#cfe0f6";

/** A mark on a part, in the colour of the version it is of. The letters stay on it. */
function Mark(props: { box: Box; color: string; part: number }) {
  const { box, color, part } = props;
  return (
    <div
      style={{
        position: "absolute",
        left: box.x * RASTER,
        top: box.y * RASTER,
        width: box.width * RASTER * part,
        height: box.height * RASTER,
        borderRadius: 5 * RASTER,
        background: color,
        mixBlendMode: "multiply",
      }}
    />
  );
}

export function App() {
  const frame = useCurrentFrame();
  const lifts = useLifts("intro-light");
  const menuDrawing = useDrawing(MENU_PLAN, frame, "menu", DOT);
  if (!lifts) return null;
  const { picker, code } = lifts["v1.3.0"];
  const { menu } = lifts["menu-hover"];
  const { config } = lifts.config;

  const [grow, out, leaves] = [go(frame, "page"), go(frame, "out"), go(frame, "leaves")];
  /** What of the page is there: the menu's place, and then all of it. */
  const seen: Box = {
    x: mix(menu.x, 0, grow),
    y: mix(menu.y, 0, grow),
    width: mix(menu.width, PAGE.width, grow),
    height: mix(menu.height, PAGE.height, grow),
  };
  /** The menu comes around its two rows, which are there first. */
  const there = fade(frame, at("menu"), 12);
  /** It folds up into the control above it. */
  const closed = go(frame, "folds");
  const swap = go(frame, "config");
  const [control, digits, marked] = (["control", "digits", "mark"] as const).map((name) =>
    go(frame, name),
  );
  const block = {
    width: mix(code.width, config.width, swap),
    height: mix(code.height, config.height, swap),
  };
  const version = (part: number) => interpolateColors(part, [0, 1], ["#f9dc8b", "#bde6cb"]);

  return (
    <>
      {frame >= at("page") && leaves < 0.995 && (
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
      {out > 0.001 && frame < over("controlOut") && (
        <Part box={picker} at={pickerAt(frame)} radius={6} high={0.12 * FRONT * out}>
          <Picture file="v1.3.0" box={picker} />
          <div style={{ opacity: fade(frame, at("control"), 16) }}>
            <Picture file="v1.4.0" box={picker} />
          </div>
          <Roll letters={CONTROL_LETTERS} box={picker} go={control} />
          <Mark
            box={{ ...VERSION, x: VERSION.x - picker.x, y: VERSION.y - picker.y }}
            color={version(control)}
            part={marked}
          />
        </Part>
      )}
      {out > 0.001 && (
        <Part box={{ ...code, ...block }} at={codeAt(frame)} radius={8} high={0.12 * FRONT * out}>
          <div style={{ position: "absolute", inset: 0, background: PAPER }} />
          {swap < 0.998 && (
            <Shifted by={-swap * block.height} box={code}>
              <Picture file={digits < 0.5 ? "v1.3.0" : "v1.4.0"} box={code} />
              <Hairline />
              <Roll letters={CODE_LETTERS} box={code} go={digits} />
              <Mark box={DIGITS} color={version(digits)} part={marked} />
            </Shifted>
          )}
          {swap > 0.002 && (
            <Shifted by={(1 - swap) * block.height} box={config}>
              <Picture file="config" box={config} />
              <Mark box={ADDRESS} color={LIT} part={go(frame, "url")} />
            </Shifted>
          )}
        </Part>
      )}
      {closed < 0.99 && frame > at("menu") && (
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
      <Said />
    </>
  );
}

const CONNECT = "Connect your agent.";
/** What is said about the config, over it. */
function Said() {
  const frame = useCurrentFrame();
  if (frame < at("connect")) return null;
  return (
    <Stand at={seenAt(0, 0)}>
      <Frame style={{ overflow: "visible", transformOrigin: "0 0", scale: String(1 / NEAR) }}>
        <Rolling
          text={CONNECT}
          x={133}
          foot={310}
          size={150}
          up={(i, n) => goes(frame, "connect", i, n) - 1}
        />
      </Frame>
    </Stand>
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
  const { mask, surface, drawing } = useDrawing(PAGE_PLAN, useCurrentFrame(), "draws", DOT);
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
