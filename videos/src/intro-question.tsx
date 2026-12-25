// The question of the promotional film: one question, two versions, each on a chip of its colour. The
// question is typed around the chips, and then they are the two rows in the menu of the app.
import { interpolateColors, useCurrentFrame } from "remotion";
import { MONO } from "./assets.ts";
import { DOT, MARKED, RING } from "./intro-app.tsx";
import { Frame, Glyph, Rolling } from "./intro-letters.tsx";
import { INK, LAMP, NEWER } from "./intro-look.ts";
import { cameraAt, project } from "./intro-space.ts";
import { at, ease, go, goes, mix, over } from "./intro-time.ts";
import { type Letter, line } from "./intro-type.ts";
import { QUESTION_LINES, QUESTION_PRESSES, type TypedLine, typed } from "./intro-typed.ts";
import type { Box } from "./recording.ts";

const VERSIONS = ["v1.3.0", "v1.4.0"] as const;
const DIGIT = 3;
const SIZE = 96;
const footOf = (row: number) => 452 + row * 1.42 * SIZE;
/** The colour goes so far beside a version. */
const PAD = 0.2 * SIZE;

interface Piece {
  x: number;
  letters: Letter[];
}
/** Where every letter of the question stands, and the chips in it. */
function question() {
  const texts = ["in ", VERSIONS[0], ", and in ", VERSIONS[1], "?"];
  const pads = [1.2 * PAD, 1.4 * PAD, 1.2 * PAD, 1.4 * PAD, 0];
  const parts = texts.map((text) => line(text, SIZE));
  let x = 960 - parts.reduce((sum, { wide }, i) => sum + wide + pads[i], 0) / 2;
  const last: Piece[] = parts.map(({ letters, wide }, i) => {
    const piece = { x, letters };
    x += wide + pads[i];
    return piece;
  });
  const lines: Piece[][] = [
    ...QUESTION_LINES.slice(0, 2).map((text) => {
      const { letters, wide } = line(text, SIZE);
      return [{ x: 960 - wide / 2, letters }];
    }),
    last,
  ];
  const chips = [1, 3].map((k) => ({
    x: last[k].x - PAD,
    y: footOf(2) - 0.92 * SIZE,
    width: parts[k].wide + 2 * PAD,
    height: 1.22 * SIZE,
  }));
  return { lines, chips };
}
const typedLines = (): TypedLine[] =>
  question().lines.map((pieces, row) => ({
    y: footOf(row) - 0.33 * SIZE,
    stops: [
      pieces[0].x,
      ...pieces.flatMap(({ x, letters }) => letters.map((l) => x + l.x + l.wide)),
    ],
  }));

const SAID = ["One question.", "Two versions."];
const LARGE = 168;

/** What is said, and what is asked. */
export function Words() {
  const frame = useCurrentFrame();
  if (frame < at("asks")) {
    const left = 960 - line(SAID[0], LARGE).wide / 2;
    return (
      <Frame>
        {SAID.map((text, row) => (
          <Rolling
            key={text}
            text={text}
            x={left}
            foot={318 + 1.1 * LARGE * row}
            size={LARGE}
            up={(i, n) =>
              goes(frame, row ? "two" : "one", i, n) - 1 + goes(frame, "saidOut", row, 2)
            }
          />
        ))}
      </Frame>
    );
  }
  const { lines } = question();
  const { reached, x, y } = typed(typedLines(), QUESTION_PRESSES, frame);
  const out = (row: number) => goes(frame, "askedOut", row, 3);
  return (
    <Frame>
      {lines.map((pieces, row) => (
        <g key={QUESTION_LINES[row]}>
          <clipPath id={`asked${row}`}>
            {/* The cursor uncovers the letters, and at the end they leave over the edge of their line. */}
            <rect
              x={0}
              y={footOf(row) - 0.9 * SIZE}
              width={frame < over("asks") ? reached[row] : 1920}
              height={1.2 * SIZE}
            />
          </clipPath>
          <g clipPath={`url(#asked${row})`}>
            {pieces.map(({ x, letters }, k) =>
              row === 2 && k % 2 === 1
                ? null
                : letters.map(({ letter, d, x: own }, i) => (
                    <Glyph
                      key={`${letter} ${k} ${i}`}
                      d={d}
                      x={x + own}
                      y={footOf(row) - 1.2 * SIZE * out(row)}
                    />
                  )),
            )}
          </g>
        </g>
      ))}
      {frame < over("asks") && (
        <rect x={x + 4} y={y - 0.49 * SIZE} width={11} height={0.98 * SIZE} rx={5} fill={LAMP} />
      )}
    </Frame>
  );
}

/** The two chips, and the rows they become. `rows` are the versions in the menu, on the page. */
export function Chips({ rows }: { rows: [older: Box, newer: Box] }) {
  const frame = useCurrentFrame();
  const { chips } = question();
  const camera = cameraAt(frame);
  const on = ({ x, y, width, height }: Box) => {
    const { size, ...corner } = project(camera, { x, y, z: DOT.z });
    return { ...corner, width: width * size, height: height * size, size };
  };
  /** Until the menu is there, these letters are the film's. */
  const own = frame < over("menu");
  const chip = (i: number) => {
    const opens = i ? 1 : go(frame, "chipOne");
    const comes = i ? go(frame, "chipTwo") : 1;
    // The newer one goes first, to the upper row. The gold of the other fills its row as it lands.
    const home = goes(frame, "rows", 1 - i, 2);
    const fills = i ? home : ease(frame, at("rows") + 24, 20);
    const row = on(i ? { x: RING.x - 5.5, y: RING.y - 5.5, width: 11, height: 11 } : MARKED);
    const start = mix(chips[0].x, chips[i].x, comes);
    const box = {
      x: mix(start, row.x, home),
      y: mix(chips[i].y, row.y, home),
      width: mix(mix(chips[i].width * opens, i ? 0 : 62 * row.size, home), row.width, fills),
      height: mix(chips[i].height, row.height, home),
    };
    const letters = [0, 1].map((k) => line(VERSIONS[k], SIZE).letters);
    const place = on(rows[i]);
    const size = mix(SIZE, (13 * place.size) / 1.02, home);
    const x = mix(start + PAD, place.x, home);
    const foot = mix(footOf(2), place.y + 14.3 * place.size, home);
    const id = `chip${i}`;
    return (
      <g key={id} opacity={i && frame < at("chipTwo") ? 0 : 1}>
        <rect
          {...box}
          rx={mix(20, i ? 5.5 * row.size : 6 * row.size, home)}
          fill={i ? interpolateColors(comes, [0, 1], [LAMP, NEWER]) : LAMP}
          // The ring of the menu is there in its place.
          opacity={i ? 1 - go(frame, "menu") : 1 - go(frame, "pick")}
        />
        {own &&
          (home < 0.5 ? (
            <>
              <clipPath id={id}>
                <rect {...(home > 0 ? { x: 0, y: 0, width: 1920, height: 1080 } : box)} />
              </clipPath>
              <g clipPath={`url(#${id})`}>
                {letters[0].map(({ letter, d, x: near }, k) => {
                  const scaled = `translate(${x} ${foot}) scale(${size / SIZE})`;
                  if (k !== DIGIT || !i || comes === 1)
                    return (
                      <g key={`${letter} ${k}`} transform={scaled}>
                        <Glyph d={comes === 1 ? letters[i][k].d : d} x={near} y={0} />
                      </g>
                    );
                  // 3 goes up and out, and 4 comes after it.
                  return [d, letters[1][k].d].map((curve, turn) => (
                    <g key={curve.slice(0, 30)} transform={scaled}>
                      <Glyph d={curve} x={near} y={1.22 * SIZE * (turn - comes)} />
                    </g>
                  ));
                })}
              </g>
            </>
          ) : (
            // At its fastest it changes to the letters the app has.
            <text
              x={x}
              y={foot}
              fontFamily={MONO}
              textRendering="geometricPrecision"
              fontSize={size * 1.012}
              fontWeight={500}
              fill={INK}
            >
              {VERSIONS[i]}
            </text>
          ))}
      </g>
    );
  };
  // What is dark stays: the letters of the menu are seen through the gold.
  return <Frame style={{ mixBlendMode: "darken" }}>{[chip(1), chip(0)]}</Frame>;
}
