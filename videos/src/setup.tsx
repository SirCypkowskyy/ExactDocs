// Video 1. Each scene is a composition of its own, and `Setup` puts them together.
import { Easing, Img, Interactive, interpolate, staticFile, useCurrentFrame } from "remotion";
import { MONO, partOf, useComponents, useTerminal, WORDS } from "./assets.ts";
import { Intro, Outro } from "./bookends.tsx";
import { FILES, LIBRARIES, PAYMENTS, REFS, REPOSITORY } from "./demo.ts";
import { Disc, Drawing, Label, Opened, Outline, Plate, Rule } from "./drawing.tsx";
import { Guard } from "./guard.tsx";
import { type Stop, Surface } from "./light.tsx";
import { SeriesLine, STATIONS } from "./line.tsx";
import { Corner, Lamp } from "./logo.tsx";
import { OFF } from "./mole.ts";
import { Enter, Headline, LitPiece, Piece, Pointer, press } from "./parts.tsx";
import { frames, INTRO, length, OUTRO, said, sceneStart, spokenAt, videoOf } from "./scenes.ts";
import { Music, Sound, type SoundName, Voice } from "./sound.tsx";
import type { Component, Line } from "./recording.ts";
import { colored, SYNTAX } from "./syntax.ts";
import { cellsAt, find, type Panel, panelBox, Terminal } from "./terminal.tsx";

const clamp = { extrapolateLeft: "clamp", extrapolateRight: "clamp" } as const;
const move = { ...clamp, easing: Easing.bezier(0.77, 0, 0.175, 1) };
const enter = { ...clamp, easing: Easing.bezier(0.23, 1, 0.32, 1) };
const scene = { layout: "absolute-fill", schema: {} } as const;

const COMMAND: Panel = { x: 120, y: 452, width: 1680, size: 38, leading: 62 };
const VOLUME = "exactdocs-data";
const COMMAND_ROWS = 6;
/** When the line of the README has become the command in the terminal, and when it runs. */
const THERE = 312;
const RUN = 340;
/** The light on the command, and at last on the volume. */
const COMMAND_STOPS = (lines: Line[]): Stop[] => [
  { ...panelBox(COMMAND, COMMAND_ROWS), at: 262 },
  { ...find(COMMAND, lines, `-v ${VOLUME}:/data`), at: 560 },
];

/** The README on GitHub, in a window as wide as its command allows. */
const PAGE = { x: 60, y: 326, width: 1800, height: 530, bar: 62 };
/** What the window shows: the place in the picture at its top left corner, and the scale. */
function readmeAt(frame: number) {
  const scroll = interpolate(frame, [44, 108], [0, 1], move);
  const near = interpolate(frame, [96, 140], [0, 1], move);
  return { left: 14 * near, top: 14 + 88 * scroll + 12 * near, scale: 1.7 + 0.25 * near };
}

/** The line in the README is selected, and becomes the command in the terminal. */
function CommandScene() {
  const frame = useCurrentFrame();
  const lines = useTerminal("docker-run")?.slice(0, COMMAND_ROWS);
  const github = useComponents("github");
  if (!lines || !github) return null;
  const click = said("setup-1", "Docker") + 8;
  const selected = frame >= click + 14;
  const leave = said("setup-1", "install") + 30;
  const view = readmeAt(frame);
  const line = partOf(
    github.selected,
    "command",
    PAGE.x - view.left * view.scale,
    PAGE.y + PAGE.bar - view.top * view.scale,
    view.scale,
  );
  // The rows without what the shell adds: the prompt, and the \ at the end.
  const pieces = lines.slice(0, 5).map(({ text }) => text.replace(/^[$>] +/, "").replace(/ \\$/, ""));
  const letter = line.width / pieces.join(" ").length;
  const colors = colored(lines.slice(0, 5).map((row) => ({ ...row, code: true })));
  const picture = selected ? github.selected : github.readme;
  // All of the command is there at once; only what comes before THERE is drawn here.
  const presses = lines.slice(0, 5).map(({ text }, i) => ({ at: THERE - 40, letters: text.length, enter: i < 4 }));
  return (
    <Guard>
      <SeriesLine station={0} at={-200} out={0} lamp={STATIONS[0]} />
      <Lamp {...STATIONS[0]} opacity={interpolate(frame, [0, 14], [1, 0], clamp)} />
      {frame < leave + 14 && (
        <Enter name="README on GitHub" at={8} out={leave}>
          <Surface box={PAGE}>
            <div
              data-role="text"
              style={{
                position: "absolute",
                left: PAGE.x + 28,
                top: PAGE.y,
                font: `400 30px/${PAGE.bar}px ${MONO}`,
                color: "#a6a6ae",
              }}
            >
              github.com/SirCypkowskyy/ExactDocs
            </div>
            <div
              style={{
                position: "absolute",
                left: PAGE.x,
                top: PAGE.y + PAGE.bar,
                width: PAGE.width,
                height: PAGE.height - PAGE.bar,
                overflow: "hidden",
              }}
            >
              <Img
                src={staticFile(picture.file)}
                style={{
                  position: "absolute",
                  left: -view.left * view.scale,
                  top: -view.top * view.scale,
                  width: picture.width * view.scale,
                  height: picture.height * view.scale,
                }}
              />
            </div>
          </Surface>
        </Enter>
      )}
      {frame >= leave && frame < THERE && (
        <div style={{ position: "absolute", inset: 0, opacity: interpolate(frame, [leave + 4, leave + 30], [0, 1], enter) }}>
          <Surface box={panelBox(COMMAND, 5)} stops={COMMAND_STOPS(lines)} />
        </div>
      )}
      {frame >= leave &&
        frame < THERE &&
        pieces.map((piece, row) => {
          const start = pieces.slice(0, row).join(" ").length + (row ? 1 : 0);
          const from = { x: line.x + start * letter, y: line.y };
          const indent = lines[row].text.indexOf(piece);
          const to = cellsAt(COMMAND, row, indent, indent);
          // First down to its row and then aside, so no two of them lie on each other.
          const down = interpolate(frame, [leave, THERE - 24], [0, 1], move);
          const go = interpolate(frame, [leave + 14, THERE - 2], [0, 1], move);
          const scale = letter / (COMMAND.size * 0.6);
          const size = scale + (1 - scale) * go;
          // The middle of the line of text moves from one place to the other.
          const middle = from.y + line.height / 2 + (to.y + to.height / 2 - from.y - line.height / 2) * down;
          const shell = interpolate(frame, [THERE - 11, THERE - 1], [0, 1], clamp);
          return (
            <div
              key={piece}
              style={{
                position: "absolute",
                left: 0,
                top: 0,
                font: `400 ${COMMAND.size}px/${COMMAND.leading}px ${MONO}`,
                fontWeight: 510,
                fontVariantLigatures: "none",
                whiteSpace: "pre",
                color: "#fff5dc",
              }}
            >
              <div
                style={{
                  position: "absolute",
                  left: from.x + (to.x - from.x) * go,
                  top: middle - COMMAND.leading / 2,
                  transformOrigin: "0 50%",
                  scale: String(size),
                }}
              >
                <div
                  style={{
                    position: "absolute",
                    inset: "7px 0",
                    background: "#355a82", // GitHub's selection, as in the picture
                    opacity: interpolate(go, [0.55, 1], [1, 0], clamp),
                  }}
                />
                <div style={{ position: "relative" }}>{piece}</div>
                <div style={{ position: "absolute", left: 0, top: 0, opacity: interpolate(go, [0.4, 1], [0, 1], clamp) }}>
                  {colors[row]
                    .filter(({ from }) => from >= indent && from < indent + piece.length)
                    .map(({ from, text, role }) => (
                      <span key={from} style={{ color: role && SYNTAX[role] }}>
                        {text}
                      </span>
                    ))}
                </div>
              </div>
              {[lines[row].text[0], row < 4 ? "\\" : ""].map((sign, i) => (
                <div
                  key={sign}
                  style={{
                    position: "absolute",
                    left: cellsAt(COMMAND, row, i ? lines[row].text.length - 1 : 0, 0).x,
                    top: to.y,
                    color: SYNTAX.comment,
                    opacity: shell,
                  }}
                >
                  {sign}
                </div>
              ))}
            </div>
          );
        })}
      {frame >= THERE && (
        <Terminal
          panel={COMMAND}
          lines={lines}
          typed={5}
          presses={presses}
          answered={RUN + 16}
          cursor={frame < RUN + 16}
          stops={COMMAND_STOPS(lines)}
        />
      )}
      <Headline name="Headline, line 1" x={120} y={166} size={100} at={18}>
        One command starts it.
      </Headline>
      <Headline name="Headline, line 2" x={120} y={280} size={100} at={said("setup-1", "Keyword") - 6}>
        It needs no model or API key.
      </Headline>
      <Pointer x={line.x + 330} y={line.y + line.height * 0.45} click={click} times={3} line="setup-1" />
      <Corner />
      <Sound name="arrive" at={THERE - 12} line="setup-1" />
      <Sound name="enter" at={RUN} line="setup-1" softer={2} />
      <Voice line="setup-1" />
    </Guard>
  );
}
export const Command = Interactive.create({ ...scene, Component: CommandScene, componentName: "Command" });

/** The container over its volume, and the volume's first layer opened into its rows. */
const BOX = { x: 120, y: 156, width: 560, height: 226 };
const DISCS = { x: 400, radius: 280, tilt: 52, height: 82, y: 512 };
const LAYERS = ["Libraries and versions", "Search index", "Accounts and tokens"];
const TABLE = { x: 800, y: 452, width: 1000, height: 442, head: 100, row: 114 };
const COLUMNS = [36, 660, 822];
const NAME = { x: DISCS.x - (VOLUME.length * 46 * 0.6) / 2, y: 908 };

function Container({ gone }: { gone: boolean }) {
  const { x, y, width } = BOX;
  const right = x + width - 36;
  if (gone) {
    return (
      <>
        <Outline {...BOX} />
        <Label x={x + 36} y={y + 82} size={44} color="#6f6f78">
          exactdocs
        </Label>
        <Label x={right} y={y + 80} size={34} words anchor="end" color="#a6a6ae" weight={400}>
          deleted
        </Label>
      </>
    );
  }
  return (
    <Plate {...BOX}>
      <Label x={x + 36} y={y + 82} size={44}>
        exactdocs
      </Label>
      <circle cx={right - 138} cy={y + 68} r={9} fill="oklch(0.75 0.14 155)" />
      <Label x={right} y={y + 80} size={34} words anchor="end" color="#c9c9cf" weight={400}>
        running
      </Label>
      <Rule x={x + 36} y={y + 114} width={width - 72} />
      {["ghcr.io/sircypkowskyy/", "exactdocs:latest"].map((part, i) => (
        <Label key={part} x={x + 36} y={y + 158 + 38 * i} size={30} color="#a6a6ae" weight={400}>
          {part}
        </Label>
      ))}
    </Plate>
  );
}

function VolumeScene() {
  const frame = useCurrentFrame();
  const lines = useTerminal("docker-run")?.slice(0, COMMAND_ROWS);
  if (!lines) return null;
  const word = find(COMMAND, lines, VOLUME);
  const gone = said("setup-2", "delete");
  const again = said("setup-2", "stays") + 22;
  const fly = interpolate(frame, [4, 46], [0, 1], move);
  const plug =
    frame < again
      ? interpolate(frame, [58, 82, gone, gone + 14], [0, 1, 1, 0], move)
      : interpolate(frame, [again + 24, again + 50], [0, 1], move);
  // The volume is built once, before the first word, and then nothing of it moves or changes.
  const built = (at: number) => {
    const go = interpolate(frame, [at, at + 30], [0, 1], enter);
    return { opacity: go, transform: `translate(0 ${24 * (1 - go)})` };
  };
  const container = (at: number) => {
    const go = interpolate(frame, [at, at + 32], [0, 1], enter);
    return { opacity: go, transform: `translate(0 ${-26 * (1 - go)})` };
  };
  const size = 38 + 8 * fly;
  return (
    <Guard skip={[[0, 60]]}>
      <Headline name="Headline, line 1" x={800} y={164} size={92} at={30}>
        Delete the container.
      </Headline>
      <Headline name="Headline, line 2" x={800} y={266} size={92} at={said("setup-2", "data") - 6}>
        Your libraries stay.
      </Headline>
      {frame < 14 && (
        <div style={{ position: "absolute", inset: 0, opacity: interpolate(frame, [0, 14], [1, 0], clamp) }}>
          <Terminal
            panel={COMMAND}
            lines={lines}
            typed={5}
            stops={COMMAND_STOPS(lines).map((stop) => ({ ...stop, at: stop.at - 700 }))}
          />
        </div>
      )}
      <Drawing title="A container that uses a volume">
        <g {...built(30)}>
          <ellipse cx={DISCS.x} cy={796} rx={290} ry={40} opacity={0.6} filter="url(#soft)" />
        </g>
        {[2, 1, 0].map((i) => (
          <g key={i} {...built(42 - i * 6)}>
            <Disc
              {...DISCS}
              y={DISCS.y + (i ? 22 : 0) + i * (DISCS.height + 6)}
              title={LAYERS[i]}
              lit={i ? 0.45 : 1}
            />
          </g>
        ))}
        <g {...built(50)}>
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
        </g>
        <g {...built(42)}>
          <Label x={DISCS.x + 28} y={446}>
            /data
          </Label>
        </g>
        <path
          d={`M${DISCS.x} ${BOX.y + BOX.height + 14}V${DISCS.y}`}
          pathLength={1}
          stroke="#f3f1ec"
          strokeWidth={5}
          strokeDasharray="1 1"
          strokeDashoffset={1 - plug}
          opacity={plug > 0 ? 1 : 0}
        />
        <circle cx={DISCS.x} cy={DISCS.y} r={13 * interpolate(frame, [74, 90], [0, 1], enter)} fill="#f5c542" />
        {frame < gone + 14 && (
          <g opacity={interpolate(frame, [gone, gone + 14], [1, 0], clamp)}>
            <g {...container(18)}>
              <Container gone={false} />
            </g>
          </g>
        )}
        {frame >= gone && frame < again + 24 && (
          <g opacity={interpolate(frame, [gone + 4, gone + 18, again, again + 20], [0, 1, 1, 0], clamp)}>
            <Container gone />
          </g>
        )}
        {frame >= again && (
          <g {...container(again)}>
            <Container gone={false} />
          </g>
        )}
      </Drawing>
      {[SYNTAX.string, "#f3f1ec"].map((color, i) => (
        <div
          key={color}
          data-role="text"
          style={{
            position: "absolute",
            left: word.x + (NAME.x - word.x) * fly,
            top: word.y + (NAME.y - 44 - word.y) * fly,
            font: `500 ${size}px/62px ${MONO}`,
            fontVariantLigatures: "none",
            color,
            opacity: i ? interpolate(fly, [0.5, 1], [0, 1], clamp) : 1,
          }}
        >
          {VOLUME}
        </div>
      ))}
      <Corner />
      <Sound name="arrive" at={44} line="setup-2" />
      <Sound name="click" at={gone} line="setup-2" softer={3} />
      <Sound name="arrive" at={again + 20} line="setup-2" />
      <Voice line="setup-2" />
    </Guard>
  );
}
export const Volume = Interactive.create({ ...scene, Component: VolumeScene, componentName: "Volume" });

function FirstVisitScene() {
  const frame = useCurrentFrame();
  const card = useComponents("setup")?.["first-visit"];
  if (!card) return null;
  // As high as the frame allows over the captions. The form's own heights: title, fields, button.
  const place = { x: 1100, y: 62, scale: 1.76 };
  const [title, fields] = [112, 419];
  const part = (from: number, to: number) => ({
    x: place.x,
    y: place.y + from * place.scale,
    width: card.width * place.scale,
    height: (to - from) * place.scale,
  });
  const reach = said("setup-3", "reach");
  return (
    <Guard>
      <Enter name="First visit" at={0}>
        <LitPiece
          component={card}
          {...place}
          round={16 * place.scale}
          cuts={[title, fields]}
          stops={[
            { ...part(0, title), at: 4 },
            { ...part(title, fields), at: said("setup-3", "admin") + 12 },
          ]}
        />
      </Enter>
      <Headline name="Headline, line 1" x={120} y={384} size={100} at={10}>
        The first visit
      </Headline>
      <Headline name="Headline, line 2" x={120} y={494} size={100} at={14}>
        creates the admin.
      </Headline>
      <Enter name="Address" at={22}>
        <div
          data-role="text"
          style={{ position: "absolute", left: 124, top: 646, font: `400 48px/64px ${MONO}`, color: "#f3f1ec" }}
        >
          localhost:3000
        </div>
        <div
          style={{
            position: "absolute",
            left: 124,
            top: 720,
            width: 14 * 48 * 0.6,
            height: 6,
            background: "#f5c542",
            transformOrigin: "0 50%",
            scale: `${interpolate(frame, [reach - 42, reach + 6], [0, 1], move)} 1`,
          }}
        />
      </Enter>
      <Corner />
      <Sound name="arrive" at={4} line="setup-3" />
      <Voice line="setup-3" />
    </Guard>
  );
}
export const FirstVisit = Interactive.create({ ...scene, Component: FirstVisitScene, componentName: "FirstVisit" });

const FIELD = { x: 120, y: 392, width: 850, height: 484 };
const SIGN_IN: Panel = { x: 1010, y: 392, width: 790, size: 36, leading: 66, inset: 38 };

function PasswordScene() {
  const frame = useCurrentFrame();
  const components = useComponents("setup");
  const lines = useTerminal("agent-config")?.slice(0, 6);
  if (!components || !lines) return null;
  const typed = [30, 44, 55, 69, 80, 95]; // each picture of the field is there from its frame on
  const shown = typed.filter((at) => at <= frame).length;
  const terminal = said("setup-4", "connect");
  const stops = [
    { ...FIELD, at: 10 },
    { ...panelBox(SIGN_IN, 6), at: terminal + 30 },
    { ...cellsAt(SIGN_IN, 5, 0, 11), at: said("setup-4", "terminal") + 20 },
  ];
  return (
    <Guard>
      <Headline name="Headline" x={120} y={204} size={90} at={0}>
        Passwords need at least 12 characters.
      </Headline>
      <Enter name="Password" at={6}>
        <LitPiece
          component={components[`password-${shown}`]}
          x={FIELD.x + 32}
          y={FIELD.y + 108}
          scale={2.3}
          panel={FIELD}
          stops={stops}
        />
      </Enter>
      <Enter name="Terminal" at={10}>
        <Terminal panel={SIGN_IN} lines={lines} typed={5} cursor stops={stops} />
      </Enter>
      <Corner />
      <Sound name="arrive" at={10} line="setup-4" />
      {typed.map((at, i) => (
        <Sound key={at} name={`key-${(i * 3 + 1) % 8}` as SoundName} at={at} line="setup-4" softer={i / 2} />
      ))}
      <Voice line="setup-4" />
    </Guard>
  );
}
export const Password = Interactive.create({ ...scene, Component: PasswordScene, componentName: "Password" });

const EMPTY = { x: 392, y: 140, scale: 2 };
/** Over and under "No libraries yet" in the card. */
const EMPTY_CUTS = [62, 92];
/** The light on the whole card, and then on that line. */
const emptyStops = (card: Component): Stop[] => [
  { ...EMPTY, width: card.width * EMPTY.scale, height: card.height * EMPTY.scale, at: 0 },
  { ...partOf(card, "none", EMPTY.x, EMPTY.y, EMPTY.scale), width: 210, at: said("setup-5", "still") + 12 },
];

function NoLibrariesScene() {
  const card = useComponents("setup")?.["no-libraries"];
  if (!card) return null;
  return (
    <Guard>
      <Enter name="Libraries" at={0}>
        <LitPiece component={card} {...EMPTY} cuts={EMPTY_CUTS} stops={emptyStops(card)} />
      </Enter>
      <Headline name="Headline" x={0} y={810} size={92} at={10} centered>
        You're signed in. No libraries yet.
      </Headline>
      <Corner />
      <Sound name="arrive" at={4} line="setup-5" />
      <Voice line="setup-5" />
    </Guard>
  );
}
export const NoLibraries = Interactive.create({ ...scene, Component: NoLibrariesScene, componentName: "NoLibraries" });

/** The repository's refs on the left, and the library that one of them becomes. */
const REPO = { x: 120, y: 420, width: 790, height: 442 };
const LIST = { x: 1090, y: 420, width: 710, height: 442 };
const TRACK = REPO.x + REPO.width - 64;
const HEAD = 100;
const ROW = 114;
/** The row of v1.4.0, which the light goes along. */
const TAG = REPO.y + HEAD + 1.5 * ROW;
export const LIBRARY = { x: LIST.x, y: TAG };

function AddScene() {
  const frame = useCurrentFrame();
  const components = useComponents("setup");
  if (!components) return null;
  const card = components["no-libraries"];
  const button = components["add-button"];
  const start = partOf(card, "add", EMPTY.x, EMPTY.y, EMPTY.scale);
  const go = interpolate(frame, [10, 58], [0, 1], move);
  const scale = 2 + go;
  const end = {
    x: LIST.x + (LIST.width - button.width * 3) / 2,
    y: LIST.y + (LIST.height - button.height * 3) / 2,
  };
  const click = said("setup-6", "add");
  const lit = interpolate(frame, [click + 8, click + 50], [0, 1], move);
  const there = click + 50;
  const built = (at: number) => {
    const up = interpolate(frame, [at, at + 32], [0, 1], enter);
    return { opacity: up, transform: `translate(0 ${20 * (1 - up)})` };
  };
  return (
    <Guard skip={[[0, 24]]}>
      {frame < 14 && (
        <div style={{ position: "absolute", inset: 0, opacity: interpolate(frame, [0, 14], [1, 0], clamp) }}>
          <LitPiece
            component={card}
            {...EMPTY}
            cuts={EMPTY_CUTS}
            stops={emptyStops(card).map((stop) => ({ ...stop, at: stop.at - 400 }))}
          />
        </div>
      )}
      <Headline name="Headline" x={0} y={200} size={104} at={30} centered>
        Next, add a git repository.
      </Headline>
      <Drawing title="A version of a git repository becomes a library">
        <g {...built(20)}>
          <Plate {...REPO}>
            <Label x={REPO.x + 40} y={REPO.y + 64} size={36}>
              {REPOSITORY}
            </Label>
            <path d={`M${TRACK} ${REPO.y + HEAD + ROW / 2}v${2 * ROW}`} stroke="#6f6f78" strokeWidth={5} />
            {REFS.map(({ ref, commit }, i) => (
              <g key={ref}>
                <Rule x={REPO.x + 2} y={REPO.y + HEAD + i * ROW} width={REPO.width - 4} />
                <Label x={REPO.x + 40} y={REPO.y + HEAD + 71 + i * ROW} size={42}>
                  {ref}
                </Label>
                <Label x={REPO.x + 300} y={REPO.y + HEAD + 71 + i * ROW} size={42} color="#c9c9cf">
                  {commit}
                </Label>
                <circle
                  cx={TRACK}
                  cy={REPO.y + HEAD + (i + 0.5) * ROW}
                  r={13}
                  fill="#232328"
                  stroke="#c9c9cf"
                  strokeWidth={5}
                />
              </g>
            ))}
          </Plate>
        </g>
        <g opacity={interpolate(frame, [there - 8, there + 12], [1, 0], clamp)}>
          <g {...built(34)}>
            <Outline {...LIST} />
          </g>
        </g>
        <path
          d={`M${TRACK} ${TAG}H${LIST.x}`}
          pathLength={1}
          stroke="#f3f1ec"
          strokeWidth={5}
          strokeDasharray="1 1"
          strokeDashoffset={1 - lit}
          opacity={lit > 0 ? 1 : 0}
        />
        {frame >= there - 6 && (
          <g {...built(there - 6)}>
            <Plate {...LIST}>
              <Label x={LIST.x + 40} y={LIST.y + 64} size={36}>
                {PAYMENTS}
              </Label>
              {FILES.map((file, i) => (
                <g key={file} opacity={interpolate(frame, [there + 4 + i * 6, there + 20 + i * 6], [0, 1], clamp)}>
                  <Rule x={LIST.x + 2} y={LIST.y + HEAD + i * ROW} width={LIST.width - 4} />
                  <Label x={LIST.x + 40} y={LIST.y + HEAD + 70 + i * ROW} size={38}>
                    {file}
                  </Label>
                </g>
              ))}
            </Plate>
          </g>
        )}
        {lit > 0 && <circle cx={TRACK + (LIST.x - TRACK) * lit} cy={TAG} r={13} fill="#f5c542" />}
      </Drawing>
      {frame < click + 26 && (
        <div style={{ position: "absolute", inset: 0, opacity: interpolate(frame, [click + 12, click + 26], [1, 0], clamp) }}>
          <Piece
            component={button}
            x={start.x + (end.x - start.x) * go}
            y={start.y + (end.y - start.y) * go}
            scale={scale}
            round={6}
            pressed={press(frame, click)}
          />
        </div>
      )}
      <Pointer x={LIST.x + LIST.width / 2 + 60} y={LIST.y + LIST.height / 2 + 14} click={click} line="setup-6" />
      <Corner />
      <Sound name="arrive" at={34} line="setup-6" />
      <Sound name="arrive" at={there} line="setup-6" softer={1} />
      <Voice line="setup-6" />
    </Guard>
  );
}
export const Add = Interactive.create({ ...scene, Component: AddScene, componentName: "Add" });

function SetupVideo({ music }: { music: boolean }) {
  const video = videoOf("setup");
  const from = (index: number) => frames(sceneStart(video, index));
  return (
    <>
      <Intro name="Intro" durationInFrames={frames(INTRO)} station={0} />
      <Command name="1 One command" from={from(0)} durationInFrames={length("setup-1")} />
      <Volume name="2 The volume stays" from={from(1)} durationInFrames={length("setup-2")} />
      <FirstVisit name="3 The first visit" from={from(2)} durationInFrames={length("setup-3")} />
      <Password name="4 The password" from={from(3)} durationInFrames={length("setup-4")} />
      <NoLibraries name="5 No libraries yet" from={from(4)} durationInFrames={length("setup-5")} />
      <Add name="6 Add a repository" from={from(5)} durationInFrames={length("setup-6")} />
      <Outro name="Outro" from={from(6)} durationInFrames={frames(OUTRO)} station={0} {...LIBRARY} />
      {music && <Music spoken={spokenAt(video)} end={from(6) + OFF + 5} />}
    </>
  );
}
export const Setup = Interactive.create({
  Component: SetupVideo,
  componentName: "Setup",
  layout: "absolute-fill",
  schema: { music: { type: "boolean", default: true, description: "Music" } },
});
