// How the words of the promotional film move: they come out of the line they stand on, or grow from
// narrow letters to their full width.
import { type CSSProperties, useId } from "react";
import { INK } from "./intro-look.ts";
import { type Letter, type Look, line } from "./intro-type.ts";

export const Frame = (props: { children: React.ReactNode; style?: CSSProperties }) => (
  <svg
    aria-hidden="true"
    viewBox="0 0 1920 1080"
    style={{ position: "absolute", inset: 0, width: 1920, height: 1080, ...props.style }}
  >
    {props.children}
  </svg>
);

/** One letter with its foot at x, y. `up` is how far it is above its line, in parts of its size. */
export const Glyph = (
  props: Pick<Letter, "d"> & { x: number; y: number; color?: string; opacity?: number },
) => (
  <path
    d={props.d}
    fill={props.color ?? INK}
    opacity={props.opacity}
    transform={`translate(${props.x} ${props.y})`}
  />
);

/** Words on a line with an edge above and below: a letter that is `up` by 1 is out of it, above, and
 * by -1 below. Every letter keeps the place it has in the finished words. */
export function Rolling(props: {
  text: string;
  x: number;
  foot: number;
  size: number;
  look: Look;
  up: (i: number) => number;
  color?: string;
  skip?: number;
}) {
  const { text, x, foot, size, look, up, color, skip } = props;
  const id = `line${useId().replace(/\W/g, "")}`;
  const { letters, wide } = line(text, size, () => look);
  const [above, below] = [0.86 * size, 0.24 * size];
  const ups = letters.map((_, i) => up(i));
  if (ups.every((value) => Math.abs(value) > 0.998)) return null;
  return (
    <>
      <clipPath id={id}>
        <rect
          x={x - 0.1 * size}
          y={foot - above}
          width={wide + 0.2 * size}
          height={above + below}
        />
      </clipPath>
      <g clipPath={ups.some((value) => value !== 0) ? `url(#${id})` : undefined}>
        {letters.map(
          ({ letter, d, x: at }, i) =>
            letter !== " " &&
            i !== skip &&
            Math.abs(ups[i]) < 0.998 && (
              <Glyph key={i} d={d} x={x + at} y={foot - ups[i] * (above + below)} color={color} />
            ),
        )}
      </g>
    </>
  );
}
