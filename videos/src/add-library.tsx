// The second video: a library from its repository on GitHub, and a second version of it.
import { Easing, interpolate, useCurrentFrame } from "remotion";
import { at, film, moved } from "./add-library-cues.ts";
import { Drawing, Label, Plate, Rule } from "./drawing.tsx";
import { Film, Over } from "./film.tsx";
import { Sound } from "./sound.tsx";

const YELLOW = "#f5c542";
const clamp = { extrapolateLeft: "clamp", extrapolateRight: "clamp" } as const;
const move = { ...clamp, easing: Easing.bezier(0.77, 0, 0.175, 1) };
const enter = { ...clamp, easing: Easing.bezier(0.23, 1, 0.32, 1) };

const GIT = { x: 120, y: 262, width: 760, height: 482, head: 110, row: 124 };
const COPY = { x: 1040, y: GIT.y, width: 760, height: GIT.height };
const TRACK = GIT.x + GIT.width - 64;
const rowOf = (i: number) => GIT.y + GIT.head + (i + 0.5) * GIT.row;

/** The tag moves to another commit in the repository. The imported version stays where it is. */
function Moved() {
  const frame = useCurrentFrame();
  const moves = at(11, "moves") - moved[0];
  const stays = at(11, "stays") - moved[0];
  const tag = rowOf(1) - interpolate(frame, [moves, moves + 52], [0, 1], move) * GIT.row;
  const lines = [0, 1].map((i) => GIT.y + GIT.head + i * GIT.row);
  return (
    <>
      <Drawing title="A tag moves in the repository, and the library keeps its commit">
        <Plate {...GIT}>
          <Label x={GIT.x + 40} y={GIT.y + 70} size={42} words weight={400} color="#c9c9cf">
            git repository
          </Label>
          <path d={`M${TRACK} ${rowOf(0)}V${rowOf(2)}`} stroke="#6f6f78" strokeWidth={5} />
          {["ddf57d9", "4d22cd3", "4c950dc"].map((commit, i) => (
            <g key={commit}>
              <Rule x={GIT.x + 2} y={GIT.y + GIT.head + i * GIT.row} width={GIT.width - 4} />
              <Label x={GIT.x + 330} y={rowOf(i) + 16} size={46} color="#c9c9cf">
                {commit}
              </Label>
              <circle cx={TRACK} cy={rowOf(i)} r={13} fill="#232328" stroke="#c9c9cf" strokeWidth={5} />
            </g>
          ))}
          <Label x={GIT.x + 40} y={tag + 16} size={46}>
            v1.4.0
          </Label>
          <Label x={GIT.x + 40} y={rowOf(2) + 16} size={46}>
            v1.3.0
          </Label>
        </Plate>
        <path
          d={`M${TRACK + 15} ${rowOf(1)}H${COPY.x}M${TRACK + 15} ${rowOf(2)}H${COPY.x}`}
          stroke="#c9c9cf"
          strokeWidth={5}
        />
        <Plate {...COPY}>
          <Label x={COPY.x + 60} y={COPY.y + 70} size={42} words weight={400} color="#c9c9cf">
            your copy
          </Label>
          {[
            ["v1.4.0", "4d22cd3"],
            ["v1.3.0", "4c950dc"],
          ].map(([ref, commit], i) => (
            <g key={ref}>
              <Label x={COPY.x + 60} y={rowOf(i + 1) + 16} size={46}>
                {ref}
              </Label>
              <Label x={COPY.x + 370} y={rowOf(i + 1) + 16} size={46} color="#c9c9cf">
                {commit}
              </Label>
            </g>
          ))}
          {lines.map((y) => (
            <Rule key={y} x={COPY.x + 2} y={y + GIT.row} width={COPY.width - 4} />
          ))}
        </Plate>
        <circle
          cx={COPY.x}
          cy={rowOf(1)}
          r={13 * interpolate(frame, [stays - 8, stays + 10], [0, 1], enter)}
          fill={YELLOW}
        />
      </Drawing>
      <Sound name="tick" at={moves + 40} line="add-library-11" softer={2} />
      <Sound name="lamp" at={stays - 6} line="add-library-11" softer={4} />
    </>
  );
}

export const AddLibrary = ({ music }: { music: boolean }) => (
  <Film id="add-library" timeline={film} music={music} lamp={{ x: 792, y: 531 }}>
    <Over name="The tag moves" from={moved[0]} to={moved[1]}>
      <Moved />
    </Over>
  </Film>
);
