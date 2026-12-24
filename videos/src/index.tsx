// The compositions. Each scene has its own, to work on it in Studio.
import { Composition, Folder, registerRoot, Still } from "remotion";
import { AddLibrary } from "./add-library.tsx";
import { Avatar, Banner, Thumbnail } from "./art.tsx";
import { Intro, Outro } from "./bookends.tsx";
import { ConnectAgent } from "./connect-agent.tsx";
import { IntroSample } from "./intro-film.tsx";
import { END } from "./intro-time.ts";
import { ReadSearch } from "./read-search.tsx";
import { frames, INTRO, OUTRO, videoOf, videoSeconds } from "./scenes.ts";
import { Setup } from "./setup.tsx";
import { Team } from "./team.tsx";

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
    <Composition
      id="read-search"
      component={ReadSearch}
      durationInFrames={frames(videoSeconds(videoOf("read-search")))}
      {...frame}
      defaultProps={{ music: true }}
    />
    <Composition
      id="connect-agent"
      component={ConnectAgent}
      durationInFrames={frames(videoSeconds(videoOf("connect-agent")))}
      {...frame}
      defaultProps={{ music: true }}
    />
    <Composition
      id="team"
      component={Team}
      durationInFrames={frames(videoSeconds(videoOf("team")))}
      {...frame}
      defaultProps={{ music: true }}
    />
    <Composition
      id="intro-sample"
      component={IntroSample}
      durationInFrames={END + 12}
      {...frame}
      defaultProps={{ music: "sounds/intro-owl.mp3", lift: 3572 }}
    />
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
    <Folder name="channel">
      <Still id="thumbnail" component={Thumbnail} width={1280} height={720} defaultProps={{ station: 0 }} />
      <Still id="banner" component={Banner} width={2560} height={1440} />
      <Still id="avatar" component={Avatar} width={800} height={800} />
    </Folder>
  </>
));
