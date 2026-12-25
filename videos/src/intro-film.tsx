// The promotional film (#1180): one question, two versions, each with its own answer, in the app and
// from two agents. The small light of the mole's headlamp goes through all of it.
import { Audio } from "@remotion/media";
import { AbsoluteFill, Sequence, staticFile, useCurrentFrame } from "remotion";
import { useLifts, useMono, useOutlines } from "./assets.ts";
import { Agents, Beside } from "./intro-agents.tsx";
import { setMono } from "./intro-screen.tsx";
import { App, blockAt } from "./intro-app.tsx";
import { Closing, Command } from "./intro-end.tsx";
import { Flood, Ground } from "./intro-ground.tsx";
import { Light } from "./intro-light.tsx";
import { BRIGHT } from "./intro-look.ts";
import { Ending, Opening } from "./intro-mole.tsx";
import { NEAR } from "./intro-space.ts";
import { World } from "./intro-parts.tsx";
import { Colours, MARKED, Question } from "./intro-question.tsx";
import { cameraAt, project } from "./intro-space.ts";
import { loudness } from "./intro-sounds.ts";
import {
  BACK,
  CLOSE,
  COMMAND,
  DARK,
  FLOOD,
  HOME,
  LAST,
  MENU,
  QUESTION,
  SAYS,
  WORDS_IN,
} from "./intro-time.ts";
import { setType } from "./intro-type.ts";
import type { Box } from "./recording.ts";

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

/** The terminals come out of the config, so they need its place in the frame. */
function Sessions({ code, config }: { code: Box; config: Box }) {
  const { at, width, height } = blockAt(DARK + 40, code, config);
  const { x, y } = project(cameraAt(DARK + 40), at);
  return <Agents block={{ x, y, width: width * NEAR, height: height * NEAR }} />;
}

export function IntroFilm({ music }: { music: string }) {
  const lifts = useLifts("intro-light");
  const outlines = useOutlines();
  const mono = useMono();
  if (!lifts || !outlines || !mono) return null;
  setType(outlines);
  setMono(mono);
  const { older, newer } = lifts.menu;
  return (
    <AbsoluteFill style={{ background: BRIGHT }}>
      <Scene name="The ground" from={QUESTION - 10} to={LAST + 200}>
        <Ground marked={MARKED} />
      </Scene>
      <Scene name="The mole and his light" from={0} to={WORDS_IN + 50}>
        <Opening />
      </Scene>
      <Scene name="The lamp opens" from={FLOOD} to={WORDS_IN + 50}>
        <Flood />
      </Scene>
      <Scene name="The colours of the versions" from={WORDS_IN + 40} to={MENU + 60}>
        <Colours />
      </Scene>
      <Scene name="Two versions, and the question" from={WORDS_IN - 6} to={MENU + 60}>
        <Question rows={{ older, newer }} />
      </Scene>
      <Scene name="The versions beside the window" from={BACK} to={CLOSE + 40}>
        <Beside />
      </Scene>
      <Scene name="The app" from={MENU + 10} to={DARK + 60}>
        <World>
          <App />
        </World>
      </Scene>
      <Scene name="Your version. Word for word." from={SAYS - 4} to={COMMAND + 16}>
        <Closing />
      </Scene>
      <Scene name="Claude Code and Codex" from={DARK} to={CLOSE + 40}>
        <Sessions code={lifts["v1.3.0"].code} config={lifts.config.config} />
      </Scene>
      <Scene name="The command, and the mole" from={COMMAND - 4} to={LAST + 200}>
        <Ending>
          <Command />
        </Ending>
      </Scene>
      <Scene name="The light" from={0} to={HOME + 160}>
        <Light />
      </Scene>
      {music && <Audio name="Music" src={staticFile(music)} volume={loudness} />}
    </AbsoluteFill>
  );
}
