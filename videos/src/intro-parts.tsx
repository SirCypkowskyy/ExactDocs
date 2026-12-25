// The things of the promotional film that stand in its space: the camera, a plate with an edge, and
// pieces of the recorded app. Places are CSS pixels of the recorded window.
import type { CSSProperties, ReactNode } from "react";
import { AbsoluteFill, Img, staticFile, useCurrentFrame } from "remotion";
import { cameraAt, PAGE, PERSPECTIVE, type Point, worldTransform } from "./intro-space.ts";
import type { Box } from "./recording.ts";

const DEEP: CSSProperties = {
  position: "absolute",
  left: 0,
  top: 0,
  transformStyle: "preserve-3d",
};

/** Everything in it is seen by the one camera. */
export function World({ children }: { children: ReactNode }) {
  const camera = cameraAt(useCurrentFrame());
  return (
    <AbsoluteFill style={{ perspective: PERSPECTIVE }}>
      <div style={{ ...DEEP, transformOrigin: "0 0", transform: worldTransform(camera) }}>
        {children}
      </div>
    </AbsoluteFill>
  );
}

/** Its children stand at `at`, turned `turn` degrees around the upright axis there. */
export const Stand = ({
  at,
  turn = 0,
  children,
}: {
  at: Point;
  turn?: number;
  children: ReactNode;
}) => (
  <div
    style={{
      ...DEEP,
      transformOrigin: "0 0",
      transform: `translate3d(${at.x}px, ${at.y}px, ${at.z}px) rotateY(${turn}deg)`,
    }}
  >
    {children}
  </div>
);

const place = ({ x, y, width, height }: Box): CSSProperties => ({
  position: "absolute",
  left: x,
  top: y,
  width,
  height,
});

/** How dark a soft shadow is along a side of `length`, as the stops of a gradient that begins
 * `3 * soft` before the side and ends as far after it. */
function stops(length: number, soft: number, dark: number) {
  const step = (at: number) => 1 / (1 + Math.exp((-1.7 * at) / soft));
  const ramp = Array.from({ length: 13 }, (_, i) => (i / 2 - 3) * soft);
  return [...ramp, ...ramp.map((at) => at + length)]
    .sort((a, b) => a - b)
    .map((at) => `rgb(60 52 30 / ${dark * (step(at) - step(at - length))}) ${at + 3 * soft}px`)
    .join();
}

/** What a plate throws on what is behind it: further away and softer the higher it is. Two gradients
 * make it, one through the other: a CSS shadow has a hole where its box is, and its tiles can be
 * missing while it moves in depth. */
export const Shadow = ({ box, high, dark }: { box: Box; high: number; dark: number }) => {
  const soft = 0.3 * high;
  return (
    <div
      style={{
        ...place({
          x: box.x - 3 * soft,
          y: box.y - 3 * soft,
          width: box.width + 6 * soft,
          height: box.height + 6 * soft,
        }),
        transform: `translate3d(0, ${0.4 * high}px, ${-0.5 * high}px)`,
        background: `linear-gradient(90deg, ${stops(box.width, soft, dark)})`,
        maskImage: `linear-gradient(${stops(box.height, soft, 1)})`,
      }}
    />
  );
};

/** What of `children` is in `box`, on a plate of its size. Their places don't depend on the box, and it is
 * moved by a transform: a `left` that changes goes from pixel to pixel, with all that is in it. It is
 * drawn `finer` times as large and then made smaller, for what is sharp close to the camera. */
export function Cut(props: {
  box: Box;
  radius: number;
  turned?: string;
  finer?: number;
  style: CSSProperties;
  children: ReactNode;
}) {
  const { box, radius, turned = "", finer = 1, style, children } = props;
  return (
    <div
      style={{
        position: "absolute",
        width: box.width * finer,
        height: box.height * finer,
        borderRadius: radius * finer,
        overflow: "hidden",
        transformOrigin: "0 0",
        transform: `${turned} translate3d(${box.x}px, ${box.y}px, 0) scale(${1 / finer})`,
        ...style,
      }}
    >
      <div
        style={{
          position: "absolute",
          transform: `scale(${finer}) translate(${-box.x}px, ${-box.y}px)`,
        }}
      >
        {children}
      </div>
    </div>
  );
}

const LAYER = 3;
/** The sides of its round corners, as short flat pieces: where the middle of each is, and its turn. */
const BENDS = [0, 1, 2, 3].flatMap((corner) =>
  [7.5, 22.5, 37.5, 52.5, 67.5, 82.5].map((angle) => 90 * corner + angle),
);
/** The body behind a face at depth 0: `deep` units of `color`, with straight sides between its round
 * corners, or it would be gone when it is seen from the side. */
export function Edge(props: {
  box: Box;
  deep: number;
  radius: number;
  color: string;
  side: string;
}) {
  const { box, deep, radius, color, side } = props;
  return (
    <>
      {/* As deep as the sides: Chrome leaves a part of a side out when it is higher than the frame. */}
      {Array.from({ length: Math.ceil(deep / LAYER) + 1 }, (_, i) => (
        <div
          key={i}
          style={{
            ...place(box),
            borderRadius: radius,
            background: color,
            transform: `translateZ(${-Math.min(LAYER * i + 0.5, deep - 0.5)}px)`,
          }}
        />
      ))}
      {[box.x, box.x + box.width].map((x) => (
        <div
          key={x}
          style={{
            position: "absolute",
            left: x - deep / 2,
            top: box.y + radius,
            width: deep,
            height: box.height - 2 * radius,
            background: side,
            transform: `translateZ(${-deep / 2}px) rotateY(90deg)`,
          }}
        />
      ))}
      {BENDS.map((angle) => {
        const [cos, sin] = [Math.cos, Math.sin].map((of) => of((angle * Math.PI) / 180));
        const x = box.x + box.width / 2 + Math.sign(cos) * (box.width / 2 - radius) + radius * cos;
        const y =
          box.y + box.height / 2 + Math.sign(sin) * (box.height / 2 - radius) + radius * sin;
        const long = 0.36 * radius + 1;
        return (
          <div
            key={angle}
            style={{
              ...place({ x: x - deep / 2, y: y - long / 2, width: deep, height: long }),
              background: color,
              transform: `translateZ(${-deep / 2}px) rotateZ(${angle}deg) rotateY(90deg)`,
            }}
          />
        );
      })}
    </>
  );
}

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

/** The colour of the code block. */
export const PAPER = "#f7f6f4";
/** The edges of its scroll area leave a line there, which shows at this size. This covers it. */
export const Hairline = () => (
  <div
    style={{
      position: "absolute",
      top: 33.5 * RASTER,
      width: "100%",
      height: 4 * RASTER,
      background: PAPER,
    }}
  />
);

/** A piece of the recorded page, with its left top corner at `at`, `high` above what is behind it. */
export function Part(props: {
  box: Box;
  at: Point;
  radius: number;
  high: number;
  opacity?: number;
  children: ReactNode;
}) {
  const { box, at, radius, high, opacity = 1, children } = props;
  const own = { ...box, x: 0, y: 0 };
  return (
    <Stand at={at}>
      {high > 0.5 && <Shadow box={own} high={high} dark={0.15 * opacity} />}
      <div
        style={{
          position: "absolute",
          width: box.width * RASTER,
          height: box.height * RASTER,
          borderRadius: radius * RASTER,
          transformOrigin: "0 0",
          transform: `scale(${1 / RASTER})`,
          overflow: "hidden",
          opacity,
        }}
      >
        {children}
      </div>
      {/* Its edge, where there is only light around it. */}
      <div
        style={{
          ...place(own),
          borderRadius: radius,
          boxShadow: `0 0 0 0.6px rgb(60 52 30 / ${0.16 * opacity * Math.min(1, Math.max(0, high / 60 - 1))})`,
        }}
      />
    </Stand>
  );
}

/** The letters that change, each in its own window: 3 goes up and out, 4 comes after it. */
export function Roll({ letters, box, go }: { letters: Box[]; box: Box; go: number }) {
  if (go <= 0 || go > 0.999) return null;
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
