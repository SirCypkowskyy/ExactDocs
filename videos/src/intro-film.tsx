// The promotional film (#1180). Its one device: a line of the docs stays where it is on the screen
// while what is around it changes, from the agent's terminal to the page in the app to GitHub.
// This is the sample of its style. All times are frames, and a beat of the music is 30 of them.
import { Audio } from "@remotion/media";
import type { ReactNode } from "react";
import {
  AbsoluteFill,
  Easing,
  interpolate,
  Sequence,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import { MONO, useTerminal, WORDS } from "./assets.ts";
import { App, Hub } from "./intro-app.tsx";
import {
  BEAT,
  clamp,
  enter,
  GROUND,
  HEIGHT,
  IMAGE,
  LINE,
  land,
  Underline,
  VERSION,
} from "./intro-line.tsx";
import { Session } from "./intro-session.tsx";
import { Sound } from "./sound.tsx";
import { typing } from "./typing.ts";

/** The light on the line, while the rest of the screen steps back. */
function Light({ until = Infinity }: { until?: number }) {
  const frame = useCurrentFrame();
  const on = Math.min(interpolate(frame, [0, 8], [0, 1], clamp), Math.max(0, (until - frame) / 12));
  return (
    <AbsoluteFill
      style={{
        opacity: on,
        background: `linear-gradient(${GROUND}, rgb(14 14 16 / 0.4) 70px, rgb(14 14 16 / 0.4) ${LINE.y - 190}px, transparent ${LINE.y - 105}px, transparent ${LINE.y + 45}px, rgb(14 14 16 / 0.4) ${LINE.y + 130}px, rgb(14 14 16 / 0.4) ${HEIGHT - 80}px, ${GROUND} ${HEIGHT}px)`,
      }}
    />
  );
}

/** The underline marks the version in the call, lets go while the text runs past, and marks the image
 * in the result as it lands. With `back` it comes from the image of the call before. */
function Follow({ back = false }: { back?: boolean }) {
  const frame = useCurrentFrame();
  if (frame >= 2 * BEAT - 4) {
    return (
      <Underline
        {...IMAGE}
        grow={interpolate(frame, [2 * BEAT - 4, 2 * BEAT + 8], [0, 1], enter)}
      />
    );
  }
  const image = back ? interpolate(frame, [0, 12], [1, 0], enter) : 0;
  const drawn = back ? 1 : interpolate(frame, [4, 16], [0, 1], enter);
  return (
    <Underline
      from={VERSION.from + (IMAGE.from - VERSION.from) * image}
      letters={VERSION.letters + (IMAGE.letters - VERSION.letters) * image}
      grow={drawn * interpolate(frame, [BEAT, BEAT + 7], [1, 0], clamp)}
    />
  );
}

/** The underline stays where it is while the screen around it changes, and answers each cut in `cuts`. */
function Stays({ cuts, grows = false }: { cuts: number[]; grows?: boolean }) {
  const frame = useCurrentFrame();
  const cut = cuts.findLast((at) => at <= frame);
  const kick =
    cut === undefined ? 0 : 0.09 * (1 - interpolate(frame, [cut, cut + 14], [0, 1], enter));
  return (
    <Underline {...IMAGE} grow={(grows ? interpolate(frame, [0, 12], [0, 1], enter) : 1) + kick} />
  );
}

/** One line of words under the picture, each word on its way up into its place. */
function Words({ text }: { text: string }) {
  const frame = useCurrentFrame();
  const { durationInFrames: length } = useVideoConfig();
  return (
    <div
      style={{
        position: "absolute",
        left: LINE.x,
        top: HEIGHT + 50,
        display: "flex",
        gap: 18,
        font: `600 68px/88px ${WORDS}`,
        letterSpacing: "-0.02em",
        color: "#f3f1ec",
      }}
    >
      {text.split(" ").map((word, i) => (
        <span
          key={word}
          style={{
            opacity: interpolate(
              frame,
              [i * 2, i * 2 + 8, length - 6, length],
              [0, 1, 1, 0],
              clamp,
            ),
            translate: `0 ${interpolate(frame, [i * 2, i * 2 + 16], [34, 0], enter) - interpolate(frame, [length - 6, length], [0, 14], clamp)}px`,
            ...(/^v\d/.test(word) && { fontFamily: MONO, fontSize: 62, letterSpacing: "-0.03em" }),
          }}
        >
          {word}
        </span>
      ))}
    </div>
  );
}

/** The question is on its way when the film gets there, and rests for a second before Enter. */
const TYPED: [from: number, length: number] = [-30, 90];

/** The first call for a version, and then its docker command on the line. */
const query = (call: number, command: number) => (frame: number) =>
  call + (command - call) * interpolate(frame, [BEAT + 2, 2 * BEAT], [0, 1], land);

/** What is heard: the keys, the clicks, the wheel, and a landing on the line. The music is loud, so
 * these are louder than in the walkthroughs. */
function Effects() {
  const lines = useTerminal("agent-session");
  if (!lines) return null;
  const keys = typing(lines.slice(2, 4), ...TYPED).filter(({ at }, i) => at >= 0 && i % 2 === 0);
  return (
    <>
      {keys.map(({ at }, i) => (
        <Sound key={at} name={`key-${(i * 3) % 8}`} at={at} softer={-3} />
      ))}
      <Sound name="enter" at={90} softer={-6} />
      {[180, 270, 720].map((at) => (
        <Sound key={at} name="arrive" at={at} softer={-6} />
      ))}
      {[402, 414, 426, 438, 672, 684, 696].map((at) => (
        <Sound key={at} name="tick" at={at} softer={-4} />
      ))}
      {/* The last hit of the music has no bass of its own. */}
      <Sound name="arrive" at={840} softer={0} />
      <Sound name="click" at={480} softer={-9} />
      <Sound name="click" at={600} softer={-9} />
    </>
  );
}

/** The camera starts near the first words of the question and backs off as it gets longer. */
function Near({ children }: { children: ReactNode }) {
  const near = interpolate(useCurrentFrame(), [0, 34], [1.6, 1], {
    ...clamp,
    easing: Easing.bezier(0.3, 0.3, 0.5, 1),
  });
  return (
    <AbsoluteFill style={{ transformOrigin: `43px ${LINE.y}px`, scale: String(near) }}>
      {children}
    </AbsoluteFill>
  );
}

/** From the question to the same line in four places, 15 seconds. */
export const IntroSample = ({ music, drop }: { music: string; drop: number }) => (
  <AbsoluteFill style={{ background: GROUND }}>
    <div style={{ position: "absolute", width: 1920, height: HEIGHT, overflow: "hidden" }}>
      <Sequence name="Claude Code: the question" durationInFrames={120}>
        <Near>
          <Session
            row={(frame) =>
              2.5 +
              12 *
                interpolate(frame, [94, 120], [0, 1], {
                  ...clamp,
                  easing: Easing.bezier(0.5, 0, 0.9, 0.6),
                })
            }
            shown={(frame) => 3 + 16 * interpolate(frame, [93, 112], [0, 1], clamp)}
            typed={TYPED}
          />
        </Near>
      </Sequence>
      <Sequence name="Claude Code: v1.3.0" from={120} durationInFrames={90}>
        <Session row={query(21, 45)} />
        <Sequence name="Light" from={58} layout="none">
          <Light />
        </Sequence>
        <Follow />
      </Sequence>
      <Sequence name="Claude Code: v1.4.0" from={210} durationInFrames={90}>
        <Session row={query(331, 355)} />
        <Sequence name="Light" from={58} layout="none">
          <Light />
        </Sequence>
        <Follow back />
      </Sequence>
      <Sequence name="The app" from={300} durationInFrames={450}>
        <App />
      </Sequence>
      <Sequence name="The tool's result" from={750} durationInFrames={30}>
        <Session row={() => 45} />
      </Sequence>
      <Sequence name="The answer" from={780} durationInFrames={60}>
        <Session row={() => 775} indent={2} />
      </Sequence>
      <Sequence name="GitHub" from={840} durationInFrames={60}>
        <Hub />
      </Sequence>
      <Sequence name="Lamp on the page" from={300} durationInFrames={26}>
        <Stays cuts={[0]} />
      </Sequence>
      <Sequence name="Lamp on the line" from={719} durationInFrames={145}>
        <Light until={145} />
        <Stays cuts={[31, 61, 121]} grows />
      </Sequence>
    </div>
    <Sequence name="Words: Ask" from={4} durationInFrames={112}>
      <Words text="Ask about two versions." />
    </Sequence>
    <Sequence name="Words: First" from={120} durationInFrames={88}>
      <Words text="Claude Code asks for v1.3.0" />
    </Sequence>
    <Sequence name="Words: Then" from={210} durationInFrames={88}>
      <Words text="Then it asks for v1.4.0" />
    </Sequence>
    <Sequence name="Words: Page" from={302} durationInFrames={174}>
      <Words text="Here is the page it came from." />
    </Sequence>
    <Sequence name="Words: Pick" from={480} durationInFrames={118}>
      <Words text="Pick the version you use." />
    </Sequence>
    <Sequence name="Words: Release" from={600} durationInFrames={118}>
      <Words text="You get the docs of that release." />
    </Sequence>
    <Sequence name="Words: Same" from={720} durationInFrames={190}>
      <Words text="The same command, word for word." />
    </Sequence>
    <Effects />
    {music && (
      <>
        <Audio
          name="Music"
          src={staticFile(music)}
          trimBefore={drop - 120}
          durationInFrames={600}
          volume={0.5}
        />
        <Audio
          name="Music: its end"
          src={staticFile(music)}
          from={600}
          trimBefore={drop + 1680}
          durationInFrames={300}
          volume={0.5}
        />
      </>
    )}
  </AbsoluteFill>
);
