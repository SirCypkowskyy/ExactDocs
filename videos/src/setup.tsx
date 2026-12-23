// The first video: from the command in the README to the empty list of libraries.
import { Easing, interpolate, useCurrentFrame } from "remotion";
import { useTerminal } from "./assets.ts";
import { LIBRARIES } from "./demo.ts";
import { Disc, Drawing, Label, Opened, Outline, Plate, Rule } from "./drawing.tsx";
import { Film, Over } from "./film.tsx";
import { Shell } from "./shell.tsx";
import { again, film, left, STEPS, terminal } from "./setup-cues.ts";
import { Sound } from "./sound.tsx";
import { shell } from "./syntax.ts";

const clamp = { extrapolateLeft: "clamp", extrapolateRight: "clamp" } as const;
const move = { ...clamp, easing: Easing.bezier(0.77, 0, 0.175, 1) };
const enter = { ...clamp, easing: Easing.bezier(0.23, 1, 0.32, 1) };

const VOLUME = "exactdocs-data";
/** The container over its volume, and the volume's first layer opened into its rows. */
const BOX = { x: 120, y: 156, width: 560, height: 226 };
const DISCS = { x: 400, radius: 280, tilt: 52, height: 82, y: 512 };
const LAYERS = ["Libraries and versions", "Search index", "Accounts and tokens"];
const TABLE = { x: 800, y: 452, width: 1000, height: 442, head: 100, row: 114 };
const COLUMNS = [36, 660, 822];

/** A container with the start of its ID, as the terminal printed it. */
function Container({ id, gone }: { id: string; gone?: boolean }) {
  const { x, y, width } = BOX;
  const right = x + width - 36;
  const rows = (
    <>
      <Label x={x + 36} y={y + 82} size={44} color={gone ? "#6f6f78" : undefined}>
        exactdocs
      </Label>
      {!gone && <circle cx={right - 138} cy={y + 68} r={9} fill="oklch(0.75 0.14 155)" />}
      <Label x={right} y={y + 80} size={34} words anchor="end" color="#c9c9cf" weight={400}>
        {gone ? "deleted" : "running"}
      </Label>
      <Rule x={x + 36} y={y + 118} width={width - 72} />
      <Label x={x + 36} y={y + 178} size={36} color={gone ? "#6f6f78" : "#c9c9cf"} weight={400}>
        {id}
      </Label>
    </>
  );
  return gone ? (
    <>
      <Outline {...BOX} />
      {rows}
    </>
  ) : (
    <Plate {...BOX}>{rows}</Plate>
  );
}

/** The container is gone, its volume isn't, and a new container finds everything in it. */
function Volume() {
  const frame = useCurrentFrame();
  const ids = useTerminal("docker-run")?.flatMap(({ text }) => text.match(/^[0-9a-f]{12}(?=[0-9a-f]{52}$)/) ?? []);
  if (!ids) return null;
  const start = again - left;
  const plug = interpolate(frame, [start + 24, start + 50], [0, 1], move);
  const fall = interpolate(frame, [start, start + 32], [0, 1], enter);
  const aside = interpolate(frame, [start - 34, start + 8], [0, 1], move);
  return (
    <>
      <Drawing title="A container that is deleted, and the volume it used">
        <ellipse cx={DISCS.x} cy={796} rx={290} ry={40} opacity={0.6} filter="url(#soft)" />
        {[2, 1, 0].map((i) => (
          <Disc
            key={i}
            {...DISCS}
            y={DISCS.y + (i ? 22 : 0) + i * (DISCS.height + 6)}
            title={LAYERS[i]}
            lit={i ? 0.45 : 1}
          />
        ))}
        <Opened
          from={[DISCS.x + DISCS.radius, DISCS.y, DISCS.y + DISCS.height]}
          to={[TABLE.x, TABLE.y + 18, TABLE.y + 424]}
        />
        <Plate {...TABLE}>
          {["library", "version", "commit"].map((name, i) => (
            <Label key={name} x={TABLE.x + COLUMNS[i]} y={TABLE.y + 66} size={34} words color="#a6a6ae" weight={400}>
              {name}
            </Label>
          ))}
          {LIBRARIES.map(({ library, ref, commit }, i) => (
            <g key={library + ref}>
              <Rule x={TABLE.x + 2} y={TABLE.y + TABLE.head + i * TABLE.row} width={TABLE.width - 4} />
              {[library, ref, commit].map((text, column) => (
                <Label
                  key={text}
                  x={TABLE.x + COLUMNS[column]}
                  y={TABLE.y + TABLE.head + 69 + i * TABLE.row}
                  size={34}
                  color={column === 2 ? "#c9c9cf" : undefined}
                >
                  {text}
                </Label>
              ))}
            </g>
          ))}
        </Plate>
        <Label x={DISCS.x + 28} y={446}>
          /data
        </Label>
        <Label x={DISCS.x} y={908} size={46} anchor="middle">
          {VOLUME}
        </Label>
        <path
          d={`M${DISCS.x} ${BOX.y + BOX.height + 14}V${DISCS.y}`}
          pathLength={1}
          stroke="#f3f1ec"
          strokeWidth={5}
          strokeDasharray="1 1"
          strokeDashoffset={1 - plug}
          opacity={plug > 0 ? 1 : 0}
        />
        <circle cx={DISCS.x} cy={DISCS.y} r={13} fill="#f5c542" />
        <g transform={`translate(${(TABLE.x - BOX.x) * aside} 0)`}>
          <Container id={ids[0]} gone />
        </g>
        {frame >= start && (
          <g opacity={fall} transform={`translate(0 ${-26 * (1 - fall)})`}>
            <Container id={ids[1]} />
          </g>
        )}
      </Drawing>
      <Sound name="arrive" at={start + 20} softer={3} />
    </>
  );
}

export const Setup = ({ music }: { music: boolean }) => (
  <Film id="setup" timeline={film} music={music} lamp={{ x: 67, y: 415 }}>
    <Over name="The terminal" from={terminal} to={left}>
      <Shell
        id="setup"
        name="docker-run"
        from={terminal}
        steps={STEPS}
        size={44}
        colors={shell}
      />
    </Over>
    <Over name="The volume stays" from={left} to={film.covered[0][1]}>
      <Volume />
    </Over>
  </Film>
);
