// What the shots are put together from: a headline, an entrance, a component, the pointer.
import type { ReactNode } from "react";
import { AbsoluteFill, Easing, Img, Interactive, interpolate, staticFile, useCurrentFrame } from "remotion";
import { MONO, WORDS } from "./assets.ts";
import { DIM, litAt, type Stop, Surface } from "./light.tsx";
import type { Box, Component } from "./recording.ts";
import { Sound } from "./sound.tsx";

const clamp = { extrapolateLeft: "clamp", extrapolateRight: "clamp" } as const;
const enter = { ...clamp, easing: Easing.bezier(0.23, 1, 0.32, 1) };

function HeadlineText(props: {
  children: string;
  x: number;
  y: number;
  size: number;
  at: number;
  centered?: boolean;
}) {
  const { children, x, y, size, at, centered = false } = props;
  const frame = useCurrentFrame();
  return (
    <div
      data-role="headline"
      style={{
        position: "absolute",
        left: centered ? 0 : x,
        right: centered ? 0 : undefined,
        top: y,
        textAlign: centered ? "center" : "left",
        whiteSpace: "pre",
        font: `600 ${size}px/${Math.round(size * 1.1)}px ${WORDS}`,
        letterSpacing: "-0.02em",
        color: "#f3f1ec",
        opacity: interpolate(frame, [at, at + 32], [0, 1], enter),
        translate: interpolate(frame, [at, at + 32], ["0px 20px", "0px 0px"], enter),
      }}
    >
      {children}
    </div>
  );
}
/** One line of a headline. It rises into its place at frame `at`. */
export const Headline = Interactive.create({
  Component: HeadlineText,
  componentName: "Headline",
  layout: "absolute-fill",
  schema: {
    children: { type: "string", default: "", description: "Text" },
    x: { type: "number", hiddenFromList: false, default: 120, description: "Left" },
    y: { type: "number", hiddenFromList: false, default: 150, description: "Top" },
    size: { type: "number", hiddenFromList: false, default: 92, min: 88, max: 104, description: "Size" },
    at: { type: "number", hiddenFromList: false, default: 0, step: 1, description: "Enters at frame" },
    centered: { type: "boolean", default: false, description: "Centered" },
  },
});

function Entering({ at, out = 9999, children }: { at: number; out?: number; children: ReactNode }) {
  const frame = useCurrentFrame();
  return (
    <AbsoluteFill
      style={{
        opacity:
          interpolate(frame, [at, at + 32], [0, 1], enter) *
          interpolate(frame, [out, out + 14], [1, 0], clamp),
        translate: interpolate(frame, [at, at + 32], ["0px 20px", "0px 0px"], enter),
      }}
    >
      {children}
    </AbsoluteFill>
  );
}
/** Whatever is in it rises into its place at frame `at` and is gone after `out`. */
export const Enter = Interactive.create({
  Component: Entering,
  componentName: "Enter",
  layout: "absolute-fill",
  schema: {
    at: { type: "number", hiddenFromList: false, default: 0, step: 1, description: "Enters at frame" },
    out: { type: "number", hiddenFromList: false, default: 9999, step: 1, description: "Leaves at frame" },
  },
});

/** Pixels of the product, whole. `round` are its corners, if it stands on another ground there. */
export function Piece(props: {
  component: Component;
  x: number;
  y: number;
  scale: number;
  round?: number;
  pressed?: number;
}) {
  const { component, x, y, scale, round, pressed = 1 } = props;
  return (
    <Img
      data-role="object"
      src={staticFile(component.file)}
      style={{
        position: "absolute",
        left: x,
        top: y,
        width: component.width * scale,
        height: component.height * scale,
        clipPath: round ? `inset(0 ${scale}px 0 0 round ${round * scale}px)` : undefined,
        scale: pressed,
      }}
    />
  );
}

/** A component in the light of `stops`, on a panel of its own ground. `cuts` are the heights in the
 * component between its parts, where there is only ground: each part is lit as a whole. */
export function LitPiece(props: {
  component: Component;
  x: number;
  y: number;
  scale: number;
  stops: Stop[];
  cuts?: number[];
  panel?: Box;
  round?: number;
}) {
  const { component, x, y, scale, stops, cuts = [], round } = props;
  const frame = useCurrentFrame();
  const { width, height } = { width: component.width * scale, height: component.height * scale };
  const place = { position: "absolute", left: x, top: y, width, height, mixBlendMode: "lighten" } as const;
  const edges = [0, ...cuts.filter((cut) => cut < component.height), component.height];
  const rim = 2 * scale;
  const inside = `M ${rim} ${rim} H ${width - rim} V ${height - rim} H ${rim} Z`;
  return (
    <Surface box={props.panel ?? { x, y, width, height }} stops={stops} round={round} bare={!props.panel}>
      <Img src={staticFile(component.file)} style={{ ...place, opacity: DIM, filter: "grayscale(1)" }} />
      {edges.slice(1).map((to, i) => {
        const [top, bottom] = [edges[i] * scale, to * scale];
        return (
          <Img
            key={to}
            src={staticFile(component.file)}
            style={{
              ...place,
              opacity: litAt(stops, frame, { x, y: y + top, width, height: bottom - top }),
              clipPath: `inset(${top}px 0 ${height - bottom}px 0)`,
            }}
          />
        );
      })}
      {!props.panel && ( // its own border, which doesn't dim
        <Img
          src={staticFile(component.file)}
          style={{ ...place, clipPath: `path(evenodd, "M 0 0 H ${width} V ${height} H 0 Z ${inside}")` }}
        />
      )}
    </Surface>
  );
}

/** How far a control is pressed at `frame`, if the click is at `click`. */
export const press = (frame: number, click: number) =>
  interpolate(frame, [click - 3, click, click + 4, click + 10], [1, 0.97, 0.97, 1], clamp);

/** A place the pointer rests at from frame `at`, and clicks if it has to. */
export interface Rest {
  x: number;
  y: number;
  at: number;
  /** How many times it clicks there; once if not set, 0 for not at all. */
  clicks?: number;
}
/** The pointer comes in, goes from one place of `path` to the next, and leaves after the last. */
export function Pointer({ path, line }: { path: Rest[]; line: string }) {
  const frame = useCurrentFrame();
  const [first, last] = [path[0], path[path.length - 1]];
  const go = (at: number) =>
    interpolate(frame, [at - 54, at - 8], [0, 1], {
      ...clamp,
      easing: Easing.bezier(0.77, 0, 0.175, 1),
    });
  let [x, y] = [first.x + 260, first.y + 210];
  for (const rest of [...path, { x: last.x + 90, y: last.y + 150, at: last.at + 70 }]) {
    const near = go(rest.at);
    [x, y] = [x + (rest.x - x) * near, y + (rest.y - y) * near];
  }
  const opacity =
    interpolate(frame, [first.at - 54, first.at - 40], [0, 1], clamp) *
    interpolate(frame, [last.at + 36, last.at + 52], [1, 0], clamp);
  return (
    <>
      <svg
        viewBox="0 0 24 32"
        style={{ position: "absolute", left: x, top: y, width: 42, height: 56, opacity }}
      >
        <title>Pointer</title>
        <path
          d="M2 2 V25 L8 19.5 L12 29 L16.5 27 L12.5 17.8 H21 Z"
          fill="#0e0e10"
          stroke="#f3f1ec"
          strokeWidth={2}
          strokeLinejoin="round"
        />
      </svg>
      {path.flatMap(({ at, clicks = 1 }) =>
        Array.from({ length: clicks }, (_, i) => (
          <Sound
            key={`click at ${at + 7 * i}`}
            name="click"
            at={at + 7 * i}
            line={line}
            softer={2 * i}
          />
        )),
      )}
    </>
  );
}

/** The height of a browser window's bar with the address. */
export const BAR = 62;
/** A page of GitHub in a window. `view` is the place in the picture at the top left corner of the
 * window, in the picture's own pixels, and the scale. */
export function Browser(props: {
  box: Box;
  address: string;
  page: Component;
  view: { left: number; top: number; scale: number };
}) {
  const { box, address, page, view } = props;
  return (
    <Surface box={box}>
      <div
        data-role="text"
        style={{
          position: "absolute",
          left: box.x + 28,
          top: box.y,
          font: `400 30px/${BAR}px ${MONO}`,
          color: "#a6a6ae",
        }}
      >
        {address}
      </div>
      <div
        style={{
          position: "absolute",
          left: box.x,
          top: box.y + BAR,
          width: box.width,
          height: box.height - BAR,
          overflow: "hidden",
        }}
      >
        <Img
          src={staticFile(page.file)}
          style={{
            position: "absolute",
            left: -view.left * view.scale,
            top: -view.top * view.scale,
            width: page.width * view.scale,
            height: page.height * view.scale,
          }}
        />
      </div>
    </Surface>
  );
}
