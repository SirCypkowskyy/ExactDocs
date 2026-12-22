// What the shots are put together from: a headline, an entrance, a component, the pointer.
import type { ReactNode } from "react";
import { AbsoluteFill, Easing, Img, Interactive, interpolate, staticFile, useCurrentFrame } from "remotion";
import { WORDS } from "./assets.ts";
import type { Component } from "./recording.ts";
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

/** How far a control is pressed at `frame`, if the click is at `click`. */
export const press = (frame: number, click: number) =>
  interpolate(frame, [click - 3, click, click + 4, click + 10], [1, 0.97, 0.97, 1], clamp);

/** The pointer comes in for one click at `x`, `y`, and leaves. */
export function Pointer({ x, y, click, line }: { x: number; y: number; click: number; line: string }) {
  const frame = useCurrentFrame();
  const move = { ...clamp, easing: Easing.bezier(0.77, 0, 0.175, 1) };
  const near = interpolate(frame, [click - 54, click - 8], [1, 0], move);
  const away = interpolate(frame, [click + 24, click + 62], [0, 1], move);
  return (
    <>
      <svg
        viewBox="0 0 24 32"
        style={{
          position: "absolute",
          left: x + 260 * near + 90 * away,
          top: y + 210 * near + 150 * away,
          width: 42,
          height: 56,
          opacity:
            interpolate(frame, [click - 54, click - 40], [0, 1], clamp) *
            interpolate(frame, [click + 36, click + 52], [1, 0], clamp),
        }}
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
      <Sound name="click" at={click} line={line} />
    </>
  );
}
