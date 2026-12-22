// Video 4: so far its first scene and its eighth.
import { Easing, Interactive, interpolate, useCurrentFrame } from "remotion";
import { MONO, useTerminal } from "./assets.ts";
import { Guard } from "./guard.tsx";
import { Lamplight, type Stop } from "./light.tsx";
import { Corner } from "./logo.tsx";
import { Enter, Headline } from "./parts.tsx";
import type { Box, Line } from "./recording.ts";
import { said } from "./scenes.ts";
import { Sound, Voice } from "./sound.tsx";
import { cellsAt, Keys, type Panel, panelBox, Terminal } from "./terminal.tsx";
import { typing, wrap } from "./typing.ts";

const clamp = { extrapolateLeft: "clamp", extrapolateRight: "clamp" } as const;
const move = { ...clamp, easing: Easing.bezier(0.77, 0, 0.175, 1) };
const scene = { layout: "absolute-fill", schema: {} } as const;

const CONFIG: Panel = { x: 900, y: 300, width: 900, size: 40, leading: 64 };

/** The command is what ran, and the light is on the part she talks about. */
function ConfigScene() {
  const frame = useCurrentFrame();
  const lines = useTerminal("agent-config")?.slice(0, 6);
  if (!lines) return null;
  const line = "connect-agent-1";
  const presses = typing(lines.slice(0, 5), 24, 118);
  const answered = 152;
  /** The text of rows `from` to `to`, without the prompt of the shell. */
  const rows = (from: number, to = from): Box => {
    const letters = Math.max(...lines.slice(from, to + 1).map(({ text }) => text.length + 1));
    const start = from === 5 ? 0 : 4;
    return { ...cellsAt(CONFIG, from, start, letters), height: (to - from + 1) * CONFIG.leading };
  };
  return (
    <Guard>
      <Headline name="Headline, line 1" x={120} y={414} size={104} at={6}>
        A token for
      </Headline>
      <Headline name="Headline, line 2" x={120} y={530} size={104} at={9}>
        one client.
      </Headline>
      <Enter name="Terminal" at={0}>
        <Lamplight
          stops={[
            { ...panelBox(CONFIG, 6), at: 4 },
            { ...rows(2), at: said(line, "server") },
            { ...rows(3, 4), at: said(line, "sign") },
            { ...rows(1), at: said(line, "Claude") },
            { ...rows(5), at: said(line, "password") },
          ]}
        >
          <Terminal
            panel={CONFIG}
            lines={lines}
            typed={5}
            presses={presses}
            answered={answered}
            cursor
          />
        </Lamplight>
      </Enter>
      <Corner />
      <Sound name="arrive" at={4} line={line} />
      <Keys presses={presses} line={line} />
      <Sound name="enter" at={answered - 8} line={line} softer={2} />
      <Voice line={line} />
    </Guard>
  );
}
export const Config = Interactive.create({ ...scene, Component: ConfigScene, componentName: "Config" });

const RAIL = 304;
const COLUMNS = 40;

/** What the agent answered about `version`: from its name to the commit. */
function answer(lines: Line[], version: string): Line[] {
  const first = lines.findLastIndex(({ text }) => text.replace(/^⏺/, " ").trim() === version);
  const last = lines.findIndex(({ text }, i) => i > first && text.includes("Commit:"));
  if (first < 0 || last < 0) throw new Error(`the session has no answer about ${version}`);
  return lines.slice(first + 2, last + 1).map(({ text }) => ({ text: text.replace(/^ {2}/, "") }));
}

/** One version: its station on the line, and under it what the agent brought back. */
function Lane(props: { lines: Line[]; version: string; tag: string; file: string; x: number; at: number }) {
  const { version, tag, file, x, at } = props;
  const frame = useCurrentFrame();
  const line = "connect-agent-8";
  const lines = props.lines.flatMap(({ text }) => wrap(text, COLUMNS));
  const panel: Panel = { x, y: 396, width: 820, size: 31, leading: 56, inset: 38 };
  const box = panelBox(panel, lines.length);
  const placeOf = (text: string): Box => {
    const row = lines.findLastIndex((found) => found.text.includes(text));
    const from = lines[row].text.indexOf(text);
    return cellsAt(panel, row, from, from + text.length);
  };
  const [image, number, path] = [placeOf(`acme/payments:${tag}`), placeOf(tag), placeOf(file)];
  const moved = said(line, "file");
  const stops: Stop[] = [
    { ...box, at: at + 8 },
    { ...image, at: said(line, "tag") + 6 },
    { ...path, at: moved },
  ];
  const rule = frame < moved - 48 ? number : path;
  const drawn =
    frame < moved - 48
      ? interpolate(frame, [stops[1].at - 20, stops[1].at + 14], [0, 1], move)
      : interpolate(frame, [moved - 14, moved + 20], [0, 1], move);
  return (
    <Enter name="Lane" at={at}>
      <Lamplight stops={stops}>
        <Terminal panel={panel} lines={lines} />
      </Lamplight>
      <div
        data-role="text"
        style={{
          position: "absolute",
          left: x + 38,
          top: RAIL + 20,
          font: `600 44px/60px ${MONO}`,
          color: "#f3f1ec",
        }}
      >
        {version}
      </div>
      <div
        style={{
          position: "absolute",
          left: rule.x,
          top: rule.y + rule.height - 3,
          width: rule.width,
          height: 5,
          background: "#f5c542",
          transformOrigin: "0 50%",
          scale: `${drawn} 1`,
        }}
      />
    </Enter>
  );
}

/** One question, two lanes: each version answers with its own text, file and commit. */
function AnswersScene() {
  const frame = useCurrentFrame();
  const lines = useTerminal("agent-session");
  if (!lines) return null;
  return (
    <Guard>
      <Headline name="Headline" x={120} y={144} size={92} at={0}>
        Each version gets its own answer.
      </Headline>
      <svg viewBox="0 0 1920 1080" style={{ position: "absolute", inset: 0 }}>
        <title>v1.3.0 and v1.4.0 on one line</title>
        <path
          d={`M -20 ${RAIL} H 1940`}
          pathLength={1}
          stroke="#4a4a52"
          strokeWidth={6}
          strokeDasharray="1 1"
          strokeDashoffset={interpolate(frame, [0, 48], [1, 0], move)}
        />
        {[136, 996].map((x, i) => (
          <circle
            key={x}
            cx={x}
            cy={RAIL}
            r={15}
            fill="#0e0e10"
            stroke="#f3f1ec"
            strokeWidth={6}
            opacity={interpolate(frame, [10 + i * 16, 16 + i * 16], [0, 1], clamp)}
          />
        ))}
      </svg>
      <Lane lines={answer(lines, "v1.3.0")} version="v1.3.0" tag="1.3" file="docs/guide/setup.md" x={120} at={14} />
      <Lane lines={answer(lines, "v1.4.0")} version="v1.4.0" tag="1.4" file="docs/guide/install.md" x={980} at={26} />
      <Corner />
      <Sound name="arrive" at={18} line="connect-agent-8" />
      <Sound name="arrive" at={30} line="connect-agent-8" softer={2} />
      <Voice line="connect-agent-8" />
    </Guard>
  );
}
export const Answers = Interactive.create({ ...scene, Component: AnswersScene, componentName: "Answers" });
