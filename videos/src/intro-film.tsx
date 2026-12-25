// The promotional film (#1180): one question, two versions, each with its own answer, in the app and
// from two agents. The small light of the mole's headlamp goes through all of it.
import { Audio } from "@remotion/media";
import { AbsoluteFill, Sequence, staticFile, useCurrentFrame } from "remotion";
import { useLifts } from "./assets.ts";
import { App } from "./intro-app.tsx";
import { CLOSING, Command } from "./intro-end.tsx";
import { Light, lightAt, OPENING } from "./intro-light.tsx";
import { Line } from "./intro-line.tsx";
import { BRIGHT } from "./intro-look.ts";
import { Ending, Opening } from "./intro-mole.tsx";
import { Drawn, Question } from "./intro-open.tsx";
import { World } from "./intro-parts.tsx";
import {
  ANSWER,
  CLOSE,
  COMMAND,
  DROP,
  fade,
  HOME,
  LAST,
  MENU,
  PICK,
  QUESTION,
  SAYS,
  TURN,
  WORDS_IN,
} from "./intro-time.ts";
import { AgentsWindow } from "./intro-window.tsx";
import { ON } from "./mole.ts";
import { Sound } from "./sound.tsx";

/** The music comes with the light. Its last notes are quieter than the rest of it. */
const loudness = (frame: number) =>
  0.6 * fade(frame, 10, 100) * (1 + 0.9 * fade(frame, HOME - 14, 10));

function Agents() {
  const { row, glass, color } = lightAt(useCurrentFrame());
  return <AgentsWindow light={{ row, there: glass, color }} />;
}

/** `children` from frame `from` to `to`; they count the frames of the film. */
function Scene(props: { name: string; from: number; to: number; children: React.ReactNode }) {
  const { name, from, to, children } = props;
  const frame = useCurrentFrame();
  return (
    <Sequence name={name} durationInFrames={to}>
      {frame >= from && children}
    </Sequence>
  );
}

export function IntroFilm({ music }: { music: string }) {
  const lifts = useLifts("intro-light");
  if (!lifts) return null;
  const { older, newer, menu } = lifts.menu;
  return (
    <AbsoluteFill style={{ background: BRIGHT }}>
      <Scene name="The mole and his light" from={0} to={WORDS_IN + 30}>
        <Opening />
      </Scene>
      <Scene name="One question. Two versions." from={WORDS_IN - 10} to={QUESTION}>
        <Line words={OPENING} />
      </Scene>
      <Scene name="The app and the agents" from={MENU} to={CLOSE + 80}>
        {/* Each has its own depth, or the browser cuts one along the planes of the other. */}
        <World>
          <Agents />
        </World>
        <World>
          <App />
        </World>
      </Scene>
      <Scene name="The question" from={QUESTION - 10} to={MENU + 130}>
        <Question rows={{ older, newer }} />
      </Scene>
      <Scene name="The menu in lines" from={MENU + 44} to={DROP}>
        <Drawn menu={menu} />
      </Scene>
      <Scene name="Your version. Word for word." from={SAYS - 10} to={COMMAND + 10}>
        <Line words={CLOSING} />
      </Scene>
      <Scene name="The command, and the mole" from={COMMAND} to={LAST + 200}>
        <Ending>
          <Command />
        </Ending>
      </Scene>
      <Scene name="The light" from={0} to={HOME + 60}>
        <Light />
      </Scene>
      <Sound name="lamp" at={ON} softer={-4} />
      <Sound name="tick" at={PICK} softer={-6} />
      <Sound name="tick" at={TURN + 12} softer={-4} />
      <Sound name="arrive" at={ANSWER + 6} softer={-4} />
      <Sound name="lamp" at={LAST} softer={-4} />
      {music && <Audio name="Music" src={staticFile(music)} volume={loudness} />}
    </AbsoluteFill>
  );
}
