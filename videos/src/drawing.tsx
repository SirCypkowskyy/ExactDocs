// What the drawn data stands on: solid plates and discs in the app's dark greys. The headlamp's
// light catches their edges, and what they carry is real: names, refs, commits, files.
import type { ReactNode } from "react";
import { MONO, WORDS } from "./assets.ts";

const LIGHT = "#fff5dc";
const RULE = "#3a3a42";

/** One SVG over the whole frame, with the materials. A scene has one. */
export function Drawing({ title, children }: { title: string; children: ReactNode }) {
  const lit = (stops: [offset: number, opacity: number][]) =>
    stops.map(([offset, opacity]) => (
      <stop key={offset} offset={offset} stopColor={LIGHT} stopOpacity={opacity} />
    ));
  const grey = (stops: [offset: number, color: string][]) =>
    stops.map(([offset, color]) => <stop key={offset} offset={offset} stopColor={color} />);
  return (
    <svg viewBox="0 0 1920 1080" style={{ position: "absolute", inset: 0 }}>
      <title>{title}</title>
      <defs>
        <linearGradient id="side">
          {grey([[0, "#1b1b1f"], [0.16, "#34343b"], [0.42, "#26262b"], [1, "#121214"]])}
        </linearGradient>
        <linearGradient id="top" x1="0" x2="1" y1="0.2" y2="0.8">
          {grey([[0, "#47474f"], [0.5, "#2f2f35"], [1, "#222226"]])}
        </linearGradient>
        <linearGradient id="panel" x1="0" x2="0.4" y1="0" y2="1">
          {grey([[0, "#2b2b31"], [1, "#1d1d21"]])}
        </linearGradient>
        <linearGradient id="rim">{lit([[0, 0.95], [0.35, 0.55], [1, 0.1]])}</linearGradient>
        <linearGradient id="low">{lit([[0, 0.3], [0.5, 0.08], [1, 0]])}</linearGradient>
        <filter id="soft" x="-20%" y="-60%" width="140%" height="220%">
          <feGaussianBlur stdDeviation="14" />
        </filter>
      </defs>
      {children}
    </svg>
  );
}

/** Text in a drawing; `y` is its base line. */
export function Label(props: {
  x: number;
  y: number;
  children: string;
  size?: number;
  color?: string;
  words?: boolean;
  weight?: number;
  anchor?: "start" | "middle" | "end";
  opacity?: number;
}) {
  const { x, y, children, size = 40, color = "#f3f1ec", words, weight = 500, anchor, opacity } = props;
  const font = `${weight} ${size}px ${words ? WORDS : MONO}`;
  return (
    <text
      data-role="text"
      x={x}
      y={y}
      textAnchor={anchor}
      fill={color}
      opacity={opacity}
      style={{ font, fontVariantLigatures: "none" }}
    >
      {children}
    </text>
  );
}

/** A solid plate with its shadow. */
export function Plate(props: { x: number; y: number; width: number; height: number; children?: ReactNode }) {
  const { x, y, width, height, children } = props;
  return (
    <>
      <rect x={x} y={y + 28} width={width} height={height} rx={18} opacity={0.55} filter="url(#soft)" />
      <rect x={x} y={y + 14} width={width} height={height} rx={18} fill="#121214" />
      <g data-role="object">
        <rect x={x} y={y} width={width} height={height} rx={18} fill="url(#panel)" />
        <rect
          x={x + 1}
          y={y + 1}
          width={width - 2}
          height={height - 2}
          rx={17}
          fill="none"
          stroke="url(#rim)"
          strokeWidth={2}
        />
        {children}
      </g>
    </>
  );
}

/** A line between two rows of a plate. */
export const Rule = ({ x, y, width }: { x: number; y: number; width: number }) => (
  <path d={`M${x} ${y}h${width}`} stroke={RULE} strokeWidth={2} />
);

/** Where something is not: its outline. */
export const Outline = (props: { x: number; y: number; width: number; height: number }) => (
  <rect {...props} rx={18} fill="none" stroke={RULE} strokeWidth={2} />
);

/** A solid disc with its title around its side: `y` is the middle of its top. */
export function Disc(props: {
  x: number;
  y: number;
  radius: number;
  tilt: number;
  height: number;
  title: string;
  lit?: number;
}) {
  const { x, y, radius, tilt, height, title, lit = 1 } = props;
  const arc = (r: number, down: number) =>
    `M${x - r} ${y + down}A${r} ${(tilt * r) / radius} 0 0 0 ${x + r} ${y + down}`;
  const id = `disc-${title.replace(/\W/g, "-")}`;
  const side = `M${x - radius} ${y}A${radius} ${tilt} 0 0 0 ${x + radius} ${y}V${y + height}`;
  return (
    <g>
      <path d={`${side}A${radius} ${tilt} 0 0 1 ${x - radius} ${y + height}Z`} fill="url(#side)" />
      <path d={arc(radius - 0.5, height - 1)} fill="none" stroke="url(#low)" strokeWidth={2} />
      <ellipse cx={x} cy={y} rx={radius} ry={tilt} fill="url(#top)" />
      <ellipse
        cx={x}
        cy={y}
        rx={radius - 1}
        ry={tilt - 1}
        fill="none"
        stroke="url(#rim)"
        strokeWidth={2.5}
        opacity={lit}
      />
      <path id={id} d={arc(radius, height * 0.62)} fill="none" />
      <text data-role="text" textAnchor="middle" fill="#f3f1ec" style={{ font: `600 34px ${WORDS}` }}>
        <textPath href={`#${id}`} startOffset="50%">
          {title}
        </textPath>
      </text>
    </g>
  );
}

/** Light that falls from a side of one thing (`from`) on another (`to`): [x, top, bottom] each. */
export function Opened({ from, to }: { from: [number, number, number]; to: [number, number, number] }) {
  return (
    <>
      <path
        d={`M${from[0]} ${from[1]}L${to[0]} ${to[1]}V${to[2]}L${from[0]} ${from[2]}Z`}
        fill={LIGHT}
        opacity={0.05}
      />
      <path
        d={`M${from[0]} ${from[1]}L${to[0]} ${to[1]}M${from[0]} ${from[2]}L${to[0]} ${to[2]}`}
        stroke={LIGHT}
        strokeWidth={2}
        opacity={0.35}
      />
    </>
  );
}
