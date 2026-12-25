// How the words of the promotional film move: they come out of the line they stand on, one after the
// other.
import { type CSSProperties, useId } from "react";
import { INK } from "./intro-look.ts";
import { type Letter, line } from "./intro-type.ts";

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

/** Words on a line with an edge above and below: a word that is `up` by 1 is out of it, above, and by
 * -1 below. `up` gets the number of the word, and how many there are. */
export function Rolling(props: {
  text: string;
  x: number;
  foot: number;
  size: number;
  weight?: number;
  color?: string;
  up: (word: number, words: number) => number;
}) {
  const { text, x, foot, size, weight, up, color } = props;
  const id = `line${useId().replace(/\W/g, "")}`;
  const { letters, wide } = line(text, size, weight);
  const [above, below] = [0.86 * size, 0.26 * size];
  const words = text.split(" ").length;
  const ups = Array.from({ length: words }, (_, i) => up(i, words));
  if (ups.every((value) => Math.abs(value) > 0.998)) return null;
  const wordOf = (i: number) => text.slice(0, i).split(" ").length - 1;
  return (
    <>
      <clipPath id={id}>
        <rect x={x - size} y={foot - above} width={wide + 2 * size} height={above + below} />
      </clipPath>
      <g clipPath={ups.some((value) => value !== 0) ? `url(#${id})` : undefined}>
        {letters.map(
          ({ letter, d, x: at }, i) =>
            letter !== " " && (
              <Glyph
                key={i}
                d={d}
                x={x + at}
                y={foot - ups[wordOf(i)] * (above + below)}
                color={color}
              />
            ),
        )}
      </g>
    </>
  );
}
