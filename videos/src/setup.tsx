// Video 1. Each scene is a composition of its own, and `Setup` puts them together.
import { Easing, Interactive, interpolate, useCurrentFrame } from "remotion";
import { MONO, partOf, useComponents, useTerminal, WORDS } from "./assets.ts";
import { Intro, Outro } from "./bookends.tsx";
import { Guard } from "./guard.tsx";
import { DIM, Lamplight } from "./light.tsx";
import { SeriesLine, STATIONS } from "./line.tsx";
import { Corner, Lamp } from "./logo.tsx";
import { OFF } from "./mole.ts";
import { Enter, Headline, Piece, Pointer, press } from "./parts.tsx";
import { frames, INTRO, length, OUTRO, said, sceneStart, spokenAt, videoOf } from "./scenes.ts";
import { Music, Sound, type SoundName, Voice } from "./sound.tsx";
import { cellsAt, find, Keys, type Panel, panelBox, Terminal } from "./terminal.tsx";
import { typing } from "./typing.ts";

const clamp = { extrapolateLeft: "clamp", extrapolateRight: "clamp" } as const;
const move = { ...clamp, easing: Easing.bezier(0.77, 0, 0.175, 1) };
const enter = { ...clamp, easing: Easing.bezier(0.23, 1, 0.32, 1) };
const scene = { layout: "absolute-fill", schema: {} } as const;

const COMMAND: Panel = { x: 120, y: 452, width: 1680, size: 38, leading: 62 };
const VOLUME = "exactdocs-data";
const COMMAND_ROWS = 6;
const LIGHT_VOLUME = 452;

/** The lamp leaves the station and is the cursor of the prompt. The command is what ran. */
function CommandScene() {
  const frame = useCurrentFrame();
  const lines = useTerminal("docker-run")?.slice(0, COMMAND_ROWS);
  if (!lines) return null;
  const presses = typing(lines.slice(0, 5), 48, 118);
  const box = panelBox(COMMAND, COMMAND_ROWS);
  const prompt = cellsAt(COMMAND, 0, 2, 3);
  const go = interpolate(frame, [0, 40], [0, 1], move);
  const from = STATIONS[0];
  return (
    <Guard>
      <SeriesLine station={0} at={-200} out={0} />
      <Enter name="Terminal" at={14}>
        <Lamplight
          stops={[
            { ...box, at: 34 },
            { ...find(COMMAND, lines, `-v ${VOLUME}:/data`), at: LIGHT_VOLUME + 48 },
          ]}
        >
          <Terminal
            panel={COMMAND}
            lines={lines}
            typed={5}
            presses={presses}
            answered={204}
            cursor={frame >= 40 && frame < 204}
          />
        </Lamplight>
      </Enter>
      {frame < 40 && (
        <Lamp
          x={from.x + (prompt.x + 11 - from.x) * go}
          y={from.y + (prompt.y + 31 - from.y) * go}
          size={40 - 16 * go}
        />
      )}
      <Headline name="Headline, line 1" x={120} y={176} size={100} at={24}>
        One command starts it.
      </Headline>
      <Headline
        name="Headline, line 2"
        x={120}
        y={290}
        size={100}
        at={said("setup-1", "Keyword") - 6}
       
      >
        It needs no model or API key.
      </Headline>
      <Corner />
      <Sound name="lamp" at={34} line="setup-1" softer={2} />
      <Keys presses={presses} line="setup-1" />
      <Sound name="enter" at={186} line="setup-1" softer={2} />
      <Voice line="setup-1" />
    </Guard>
  );
}
export const Command = Interactive.create({ ...scene, Component: CommandScene, componentName: "Command" });

/** The container on top, the volume under it, a line between them. */
const BOX = { x: 1130, y: 180, width: 670, height: 210 };
const DRUM = { x: 1465, y: 570, half: 315 };
const LABEL = { x: DRUM.x - (VOLUME.length * 38 * 0.6) / 2, y: 652 };

function ContainerBox(props: { opacity: number; rise: number; caption: string }) {
  return (
    <div
      data-role="object"
      style={{
        position: "absolute",
        left: BOX.x,
        top: BOX.y,
        width: BOX.width,
        height: BOX.height,
        boxSizing: "border-box",
        border: "4px solid #a6a6ae",
        borderRadius: 14,
        background: "#17171a",
        padding: "52px 52px",
        opacity: props.opacity,
        translate: `0 ${props.rise}px`,
      }}
    >
      <div data-role="text" style={{ font: `500 40px/52px ${MONO}`, color: "#f3f1ec" }}>
        exactdocs
      </div>
      <div data-role="text" style={{ font: `400 32px/44px ${WORDS}`, color: "#a6a6ae" }}>
        {props.caption}
      </div>
    </div>
  );
}

function VolumeScene() {
  const frame = useCurrentFrame();
  const lines = useTerminal("docker-run")?.slice(0, COMMAND_ROWS);
  if (!lines) return null;
  const word = find(COMMAND, lines, VOLUME);
  const gone = said("setup-2", "delete");
  const stays = said("setup-2", "stays");
  const again = stays + 22;
  const fly = interpolate(frame, [4, 52], [0, 1], move);
  const plug =
    frame < again
      ? interpolate(frame, [62, 86, gone, gone + 18], [0, 1, 1, 0], move)
      : interpolate(frame, [again + 24, again + 54], [0, 1], move);
  const drum = interpolate(frame, [30, 62], [0, 1], enter);
  return (
    <Guard skip={[[0, 60]]}>
      <Headline name="Headline, line 1" x={120} y={418} size={96} at={34}>
        Delete the container.
      </Headline>
      <Headline name="Headline, line 2" x={120} y={526} size={96} at={said("setup-2", "data") - 6}>
        Your libraries stay.
      </Headline>
      {frame < 14 && (
        <div style={{ position: "absolute", inset: 0, opacity: interpolate(frame, [0, 14], [DIM, 0], clamp) }}>
          <Terminal panel={COMMAND} lines={lines} />
        </div>
      )}
      <svg viewBox="0 0 1920 1080" style={{ position: "absolute", inset: 0 }}>
        <title>A container that uses a volume</title>
        <rect
          {...BOX}
          rx={14}
          fill="none"
          stroke="#4a4a52"
          strokeWidth={4}
          strokeDasharray="14 12"
          opacity={interpolate(frame, [gone + 4, gone + 18, again + 10, again + 30], [0, 1, 1, 0], clamp)}
        />
        <g opacity={drum} style={{ translate: `0 ${20 * (1 - drum)}px` }}>
          <path
            d={`M ${DRUM.x - DRUM.half} ${DRUM.y} v 270 a ${DRUM.half} 46 0 0 0 ${2 * DRUM.half} 0 v -270`}
            fill="#17171a"
            stroke="#a6a6ae"
            strokeWidth={4}
          />
          <ellipse cx={DRUM.x} cy={DRUM.y} rx={DRUM.half} ry={46} fill="#1d1d21" stroke="#a6a6ae" strokeWidth={4} />
          {[0, 1, 2].map((i) => (
            <g key={i} stroke="#a6a6ae" strokeWidth={5} fill="#17171a">
              <path d={`M ${DRUM.x - 200} ${DRUM.y + 178 + i * 42} H ${DRUM.x + 200 - ((i * 70) % 110)}`} />
              {[0, 1, 2].slice(0, 3 - (i % 2)).map((n) => (
                <circle key={n} cx={DRUM.x - 150 + n * 116 + i * 18} cy={DRUM.y + 178 + i * 42} r={9} />
              ))}
            </g>
          ))}
        </g>
        <path
          d={`M ${DRUM.x} ${DRUM.y - 8} V ${BOX.y + BOX.height}`}
          pathLength={1}
          stroke="#f3f1ec"
          strokeWidth={6}
          strokeDasharray="1 1"
          strokeDashoffset={1 - plug}
          opacity={plug > 0 ? 1 : 0}
        />
      </svg>
      <div
        data-role="text"
        style={{
          position: "absolute",
          left: DRUM.x + 28,
          top: BOX.y + BOX.height + 34,
          font: `400 32px/44px ${MONO}`,
          color: "#a6a6ae",
          opacity: interpolate(plug, [0.6, 1], [0, 1], clamp),
        }}
      >
        /data
      </div>
      {frame < again ? (
        <ContainerBox
          opacity={
            interpolate(frame, [20, 52], [0, 1], enter) *
            interpolate(frame, [gone, gone + 14], [1, 0], clamp)
          }
          rise={interpolate(frame, [20, 52], [-20, 0], enter)}
          caption="container"
        />
      ) : (
        <ContainerBox
          opacity={interpolate(frame, [again, again + 32], [0, 1], enter)}
          rise={interpolate(frame, [again, again + 32], [-24, 0], enter)}
          caption="new container"
        />
      )}
      <div
        data-role="text"
        style={{
          position: "absolute",
          left: word.x + (LABEL.x - word.x) * fly,
          top: word.y + (LABEL.y - word.y) * fly,
          font: `400 38px/62px ${MONO}`,
          fontVariantLigatures: "none",
          color: "#f3f1ec",
        }}
      >
        {VOLUME}
      </div>
      <Lamp x={DRUM.x} y={DRUM.y} size={34 * interpolate(frame, [62, 78], [0, 1], enter)} />
      <Corner />
      <Sound name="arrive" at={52} line="setup-2" />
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
  const place = [120, 146, 1.52] as const;
  const whole = { x: 120, y: 146, width: card.width * 1.52, height: card.height * 1.52 };
  const reach = said("setup-3", "reach");
  return (
    <Guard>
      <Enter name="First visit" at={0}>
        <Lamplight
          stops={[
            { ...whole, at: 0 },
            { ...partOf(card, "title", ...place), width: 420, at: said("setup-3", "admin") + 6 },
          ]}
        >
          <Piece component={card} x={120} y={146} scale={1.52} />
        </Lamplight>
      </Enter>
      <Headline name="Headline, line 1" x={872} y={384} size={100} at={10}>
        The first visit
      </Headline>
      <Headline name="Headline, line 2" x={872} y={494} size={100} at={14}>
        creates the admin.
      </Headline>
      <Enter name="Address" at={22}>
        <div
          data-role="text"
          style={{ position: "absolute", left: 876, top: 646, font: `400 48px/64px ${MONO}`, color: "#f3f1ec" }}
        >
          localhost:3000
        </div>
        <div
          style={{
            position: "absolute",
            left: 876,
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

const FIELD = { x: 120, y: 384, width: 900, height: 388 };
const SIGN_IN: Panel = { x: 1080, y: 384, width: 720, size: 31, leading: 50 };

function PasswordScene() {
  const frame = useCurrentFrame();
  const components = useComponents("setup");
  const lines = useTerminal("agent-config")?.slice(0, 6);
  if (!components || !lines) return null;
  const typed = [30, 44, 55, 69, 80, 95]; // each picture of the field is there from its frame on
  const shown = typed.filter((at) => at <= frame).length;
  const terminal = said("setup-4", "connect");
  const box = panelBox(SIGN_IN, 6);
  return (
    <Guard>
      <Headline name="Headline" x={120} y={176} size={90} at={0}>
        Passwords need at least 12 characters.
      </Headline>
      <Lamplight
        stops={[
          { ...FIELD, at: 10 },
          { ...box, at: terminal + 30 },
          { ...cellsAt(SIGN_IN, 5, 0, 11), at: said("setup-4", "terminal") },
        ]}
      >
        <Enter name="Password" at={6}>
          <div
            data-role="object"
            style={{
              position: "absolute",
              left: FIELD.x,
              top: FIELD.y,
              width: FIELD.width,
              height: FIELD.height,
              boxSizing: "border-box",
              border: "1px solid #2a2a30",
              borderRadius: 14,
              background: "#17171a",
            }}
          />
          <Piece component={components[`password-${shown}`]} x={FIELD.x + 39} y={FIELD.y + 54} scale={2.4} />
        </Enter>
        <Enter name="Terminal" at={10}>
          <Terminal panel={SIGN_IN} lines={lines} cursor />
        </Enter>
      </Lamplight>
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

function NoLibrariesScene() {
  const card = useComponents("setup")?.["no-libraries"];
  if (!card) return null;
  const { x, y, scale } = EMPTY;
  return (
    <Guard>
      <Enter name="Libraries" at={0}>
        <Lamplight
          stops={[
            { x, y, width: card.width * scale, height: card.height * scale, at: 0 },
            {
              ...partOf(card, "none", x, y, scale),
              width: 210,
              at: said("setup-5", "still"),
            },
          ]}
        >
          <Piece component={card} x={x} y={y} scale={scale} />
        </Lamplight>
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

const RAIL = 600;
export const LIBRARY = { x: 1690, y: RAIL };

function AddScene() {
  const frame = useCurrentFrame();
  const components = useComponents("setup");
  if (!components) return null;
  const card = components["no-libraries"];
  const button = components["add-button"];
  const start = partOf(card, "add", EMPTY.x, EMPTY.y, EMPTY.scale);
  const go = interpolate(frame, [10, 58], [0, 1], move);
  const scale = 2 + 0.9 * go;
  const end = { x: 960 - (button.width * 2.9) / 2, y: RAIL - (button.height * 2.9) / 2 };
  const click = said("setup-6", "add");
  const drawn = interpolate(frame, [44, 92], [0, 1], move);
  const lit = interpolate(frame, [click + 4, click + 46], [0, 1], move);
  const there = frame >= click + 46;
  return (
    <Guard skip={[[0, 24]]}>
      {frame < 14 && (
        <div style={{ position: "absolute", inset: 0, opacity: interpolate(frame, [0, 14], [DIM, 0], clamp) }}>
          <Piece component={card} {...EMPTY} />
        </div>
      )}
      <Headline name="Headline" x={0} y={196} size={100} at={30} centered>
        Next, add a git repository.
      </Headline>
      <svg viewBox="0 0 1920 1080" style={{ position: "absolute", inset: 0 }}>
        <title>From a git repository to a library</title>
        <g fill="none" strokeWidth={6}>
          <path
            d={`M 230 ${RAIL} H 960`}
            pathLength={1}
            stroke="#a6a6ae"
            strokeDasharray="1 1"
            strokeDashoffset={1 - drawn}
          />
          <path
            d={`M 300 ${RAIL} L 370 ${RAIL - 80} H 520 L 590 ${RAIL}`}
            pathLength={1}
            stroke="#a6a6ae"
            strokeDasharray="1 1"
            strokeDashoffset={1 - drawn}
          />
          <path
            d={`M 960 ${RAIL} H ${LIBRARY.x}`}
            stroke="#4a4a52"
            strokeDasharray="14 12"
            opacity={interpolate(frame, [84, 104], [0, 1], clamp)}
          />
          <path
            d={`M 960 ${RAIL} H ${LIBRARY.x}`}
            pathLength={1}
            stroke="#f5c542"
            strokeDasharray="1 1"
            strokeDashoffset={1 - lit}
            opacity={lit > 0 ? 1 : 0}
          />
        </g>
        {[
          [230, 0],
          [300, 0],
          [370, -80],
          [445, -80],
          [520, -80],
          [445, 0],
          [590, 0],
          [670, 0],
        ].map(([x, up], i) => (
          <circle
            key={`${x}${up}`}
            cx={x}
            cy={RAIL + up}
            r={13}
            fill="#0e0e10"
            stroke="#a6a6ae"
            strokeWidth={6}
            opacity={interpolate(frame, [48 + i * 4, 54 + i * 4], [0, 1], clamp)}
          />
        ))}
        <circle
          cx={LIBRARY.x}
          cy={LIBRARY.y}
          r={20}
          fill={there ? "#f5c542" : "#0e0e10"}
          stroke={there ? "#f5c542" : "#4a4a52"}
          strokeWidth={6}
          opacity={interpolate(frame, [92, 108], [0, 1], clamp)}
        />
      </svg>
      <Enter name="Repository" at={64}>
        <div
          data-role="text"
          style={{ position: "absolute", left: 216, top: 660, font: `400 40px/52px ${WORDS}`, color: "#f3f1ec" }}
        >
          git repository
        </div>
      </Enter>
      <Enter name="Library" at={92}>
        <div
          data-role="text"
          style={{
            position: "absolute",
            left: LIBRARY.x - 200,
            width: 400,
            top: 660,
            textAlign: "center",
            font: `400 40px/52px ${WORDS}`,
            color: there ? "#f3f1ec" : "#a6a6ae",
          }}
        >
          library
        </div>
      </Enter>
      <Piece
        component={button}
        x={start.x + (end.x - start.x) * go}
        y={start.y + (end.y - start.y) * go}
        scale={scale}
        round={6}
        pressed={press(frame, click)}
      />
      <Pointer x={1010} y={RAIL + 14} click={click} line="setup-6" />
      <Corner />
      <Sound name="arrive" at={56} line="setup-6" />
      <Sound name="lamp" at={click + 46} line="setup-6" softer={2} />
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
  schema: { music: { type: "boolean", default: false, description: "Music" } },
});
