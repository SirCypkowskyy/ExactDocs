// The compositions. Each scene has its own, to work on it in Studio; `setup` is the whole video.
import { Composition, Folder, registerRoot } from "remotion";
import { ADD_LIBRARY, AddLibrary } from "./add-library.tsx";
import { TAKE } from "./add-library-cues.ts";
import { AddLibraryTake } from "./add-library-take.tsx";
import { Intro, Outro } from "./bookends.tsx";
import { Answers, Config } from "./connect-agent.tsx";
import { frames, INTRO, length, OUTRO, videoOf, videoSeconds } from "./scenes.ts";
import { Add, Command, FirstVisit, NoLibraries, Password, Setup, Volume } from "./setup.tsx";

const frame = { fps: 60, width: 1920, height: 1080 };

registerRoot(() => (
  <>
    <Composition
      id="setup"
      component={Setup}
      durationInFrames={frames(videoSeconds(videoOf("setup")))}
      {...frame}
      defaultProps={{ music: true }}
    />
    <Composition
      id="add-library"
      component={AddLibrary}
      durationInFrames={frames(videoSeconds(videoOf("add-library")))}
      {...frame}
      defaultProps={{ music: true }}
    />
    <Composition id="add-library-take" component={AddLibraryTake} durationInFrames={TAKE} {...frame} defaultProps={{ music: true }} />
    <Folder name="every-video">
      <Composition id="intro" component={Intro} durationInFrames={frames(INTRO)} {...frame} defaultProps={{ station: 0 }} />
      <Composition
        id="outro"
        component={Outro}
        durationInFrames={frames(OUTRO)}
        {...frame}
        defaultProps={{ station: 0, x: 1690, y: 600 }}
      />
    </Folder>
    <Folder name="setup-scenes">
      <Composition id="setup-1" component={Command} durationInFrames={length("setup-1")} {...frame} />
      <Composition id="setup-2" component={Volume} durationInFrames={length("setup-2")} {...frame} />
      <Composition id="setup-3" component={FirstVisit} durationInFrames={length("setup-3")} {...frame} />
      <Composition id="setup-4" component={Password} durationInFrames={length("setup-4")} {...frame} />
      <Composition id="setup-5" component={NoLibraries} durationInFrames={length("setup-5")} {...frame} />
      <Composition id="setup-6" component={Add} durationInFrames={length("setup-6")} {...frame} />
    </Folder>
    <Folder name="add-library-scenes">
      {ADD_LIBRARY.map(({ name, Scene }, i) => {
        const id = `add-library-${i + 1}`;
        return <Composition key={name} id={id} component={Scene} durationInFrames={length(id)} {...frame} />;
      })}
    </Folder>
    <Folder name="connect-agent-scenes">
      <Composition id="connect-agent-1" component={Config} durationInFrames={length("connect-agent-1")} {...frame} />
      <Composition id="connect-agent-8" component={Answers} durationInFrames={length("connect-agent-8")} {...frame} />
    </Folder>
  </>
));
