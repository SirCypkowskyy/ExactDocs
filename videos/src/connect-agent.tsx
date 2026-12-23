// The fourth video: a token for an agent, its config, and what it answers.
import { interpolate, useCurrentFrame } from "remotion";
import { MONO, useTerminal, WORDS } from "./assets.ts";
import { article, back, CONFIG, editor, end, film, hub, ignored, jobs, MARKS, SESSION, shell, token } from "./connect-agent-cues.ts";
import { Film, Over } from "./film.tsx";
import { KEY } from "./recording.ts";
import { timesOf } from "./scenes.ts";
import { Shell } from "./shell.tsx";
import { json, SYNTAX, shell as commands, chat, type Token } from "./syntax.ts";

const { scene } = timesOf("connect-agent");
const SIZE = 31;
const ROW = 62;

/** One file in the editor: its tab, and its rows with their numbers. */
function File(props: { name: string; left: number; width: number; rows: Token[][]; marked?: string; cursor?: boolean }) {
  const { name, left, width, rows, marked, cursor } = props;
  const text = { font: `400 ${SIZE}px/${ROW}px ${MONO}`, fontVariantLigatures: "none", whiteSpace: "pre" } as const;
  return (
    <div style={{ position: "absolute", left, width, top: 0, height: "100%", borderLeft: left ? "2px solid #2b2b31" : undefined }}>
      <div style={{ height: 78, background: "#1c1c20" }}>
        <div
          style={{
            display: "inline-block",
            height: 78,
            padding: "0 40px",
            background: "#0e0e10",
            borderTop: "3px solid #f5c542",
            boxSizing: "border-box",
            font: `400 32px/72px ${WORDS}`,
            color: "#f3f1ec",
          }}
        >
          {name}
        </div>
      </div>
      {rows.map((tokens, row) => (
        <div
          key={`${name} ${row + 1}`}
          style={{ ...text, position: "absolute", left: 0, right: 0, top: 112 + row * ROW, height: ROW, color: "#f3f1ec" }}
        >
          <span style={{ position: "absolute", width: 74, textAlign: "right", color: "#6f6f78" }}>{row + 1}</span>
          <span style={{ position: "absolute", left: 112 }}>
            {tokens.map(({ role, from, text: word }) => (
              <span
                key={from}
                style={{ color: role && SYNTAX[role], background: marked && word.includes(marked) ? "#5a4f22" : undefined }}
              >
                {word}
              </span>
            ))}
            {cursor && row === rows.length - 1 && (
              <span style={{ display: "inline-block", width: 3, height: 40, marginLeft: 3, verticalAlign: "-9px", background: "#f3f1ec" }} />
            )}
          </span>
        </div>
      ))}
    </div>
  );
}

/** The config the command wrote, with its token hidden, and beside it the file that keeps it out of git. */
function Editor() {
  const frame = useCurrentFrame() + editor;
  const lines = useTerminal("mcp-json");
  if (!lines) return null;
  const typed = interpolate(frame, [ignored, ignored + 9 * KEY * 60], [0, 9], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  return (
    <>
      <File
        name=".mcp.json"
        left={0}
        width={1250}
        rows={json(lines)}
        marked={frame >= token ? "Bearer" : undefined}
      />
      <File name=".gitignore" left={1250} width={670} rows={[[{ text: ".mcp.json".slice(0, typed), from: 0 }]]} cursor />
    </>
  );
}

/** The session from frame `from` to `to`. */
const Session = ({ from, to }: { from: number; to: number }) => (
  <Over name="Claude Code" from={from} to={to}>
    <Shell id="connect-agent" name="agent-session" from={from} steps={SESSION} size={34} leading={1.45} colors={chat} marks={MARKS} />
  </Over>
);

export const ConnectAgent = ({ music }: { music: boolean }) => (
  <Film id="connect-agent" timeline={film} music={music} lamp={{ x: 664, y: 871 }}>
    <Over name="The terminal" from={shell} to={editor}>
      <Shell id="connect-agent" name="agent-config" from={shell} steps={CONFIG} size={44} colors={commands} />
    </Over>
    <Over name="The config" from={editor} to={scene(3)}>
      <Editor />
    </Over>
    <Session from={scene(4)} to={hub} />
    <Session from={scene(8)} to={article} />
    <Session from={scene(9)} to={jobs} />
    <Session from={back} to={end} />
  </Film>
);
