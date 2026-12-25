// The promotional film (#1180): one question, two versions, each with its own answer, in the app and
// from two agents.
import { Audio } from "@remotion/media";
import { AbsoluteFill, Sequence, staticFile, useCurrentFrame } from "remotion";
import { useLifts, useMono, useOutlines } from "./assets.ts";
import { Agents, Beside } from "./intro-agents.tsx";
import { App } from "./intro-app.tsx";
import { Closing, Command } from "./intro-end.tsx";
import { Green, Stage, Under } from "./intro-ground.tsx";
import { BRIGHT } from "./intro-look.ts";
import { Ending, Opening } from "./intro-mole.tsx";
import { World } from "./intro-parts.tsx";
import { Chips, Words } from "./intro-question.tsx";
import { setMono } from "./intro-screen.tsx";
import { loudness } from "./intro-sounds.ts";
import { at, END, over } from "./intro-time.ts";
import { setType } from "./intro-type.ts";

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
  const outlines = useOutlines();
  const mono = useMono();
  if (!lifts || !outlines || !mono) return null;
  setType(outlines);
  setMono(mono);
  const { older, newer } = lifts.menu;
  return (
    <AbsoluteFill style={{ background: BRIGHT }}>
      <Scene name="The mole and his light" from={0} to={over("lamp")}>
        <Opening />
      </Scene>
      <Scene name="Green, for v1.4.0" from={at("green")} to={over("controlOut")}>
        <Green />
      </Scene>
      <Scene name="The app, and the config" from={at("menu")} to={over("ground")}>
        <World>
          <App />
        </World>
      </Scene>
      <Scene name="One question" from={at("one")} to={over("askedOut")}>
        <Words />
      </Scene>
      <Scene name="Two versions" from={at("chipOne")} to={over("pick")}>
        <Chips rows={[older, newer]} />
      </Scene>
      <Scene name="The ground of the terminals" from={at("ground")} to={over("opens")}>
        <Stage />
      </Scene>
      <Scene name="Which version" from={at("claudeLabels")} to={over("codexLabelsOut")}>
        <Beside />
      </Scene>
      <Scene name="Claude Code and Codex" from={at("window")} to={over("closes")}>
        <Agents />
      </Scene>
      <Scene name="Your version. Word for word." from={over("closes")} to={over("opens")}>
        <Closing />
        <Under />
      </Scene>
      <Scene name="The command, and the mole" from={over("opens")} to={END}>
        <Ending>
          <Command />
        </Ending>
      </Scene>
      {music && <Audio name="Music" src={staticFile(music)} volume={loudness} />}
    </AbsoluteFill>
  );
}
