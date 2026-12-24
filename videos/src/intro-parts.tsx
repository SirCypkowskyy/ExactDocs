// Pieces of the recorded app for the promotional film. Places are CSS pixels of the recorded window.
import type { ReactNode } from "react";
import { Img, staticFile } from "remotion";
import type { Box } from "./recording.ts";

export const PAGE: Box = { x: 0, y: 0, width: 1440, height: 810 };
/** The pictures are drawn this large and then made smaller, so they stay sharp. */
export const RASTER = 2.5;

export function Picture({ file, box }: { file: string; box: Box }) {
  return (
    <Img
      src={staticFile(`films/intro-light/${file}.png`)}
      style={{
        position: "absolute",
        width: PAGE.width * RASTER,
        maxWidth: "none",
        left: -box.x * RASTER,
        top: -box.y * RASTER,
      }}
    />
  );
}

/** A piece of the recorded page, with its left top corner at `x`, `y` of the screen. */
export function Part(props: {
  box: Box;
  x: number;
  y: number;
  size: number;
  radius: number;
  lift: number;
  opacity?: number;
  children: ReactNode;
}) {
  const { box, x, y, size, radius, lift, opacity = 1, children } = props;
  return (
    <>
      {/* The shadow has the size it is seen in: in the large one below are seams. */}
      <div
        style={{
          position: "absolute",
          left: x,
          top: y,
          width: box.width * size,
          height: box.height * size,
          borderRadius: radius * size,
          boxShadow: `0 ${3 * size}px ${8 * size}px rgb(60 52 30 / 0.08), 0 ${14 * size}px ${36 * size}px rgb(60 52 30 / 0.15)`,
          opacity: lift * opacity,
        }}
      />
      <div
        style={{
          position: "absolute",
          width: box.width * RASTER,
          height: box.height * RASTER,
          borderRadius: radius * RASTER,
          transformOrigin: "0 0",
          transform: `translate(${x}px, ${y}px) scale(${size / RASTER})`,
          opacity,
        }}
      >
        <div
          style={{ position: "absolute", inset: 0, borderRadius: "inherit", overflow: "hidden" }}
        >
          {children}
        </div>
      </div>
    </>
  );
}

/** The letters that change, each in its own window: 3 goes up and out, 4 comes after it. */
export function Roll({ letters, box, go }: { letters: Box[]; box: Box; go: number }) {
  if (go <= 0 || go >= 1) return null;
  return letters.map((letter) => (
    <div
      key={letter.x}
      style={{
        position: "absolute",
        left: (letter.x - box.x) * RASTER,
        top: (letter.y - box.y) * RASTER,
        width: letter.width * RASTER,
        height: letter.height * RASTER,
        overflow: "hidden",
      }}
    >
      {(["v1.3.0", "v1.4.0"] as const).map((file, i) => (
        <div
          key={file}
          style={{
            position: "absolute",
            inset: 0,
            overflow: "hidden",
            translate: `0 ${100 * (i - go)}%`,
          }}
        >
          <Picture file={file} box={letter} />
        </div>
      ))}
    </div>
  ));
}
