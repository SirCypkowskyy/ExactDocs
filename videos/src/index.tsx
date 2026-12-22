import "@fontsource-variable/schibsted-grotesk";
import { type CalculateMetadataFunction, Composition, registerRoot, staticFile } from "remotion";
import { FRAME } from "./layout.ts";
import type { Recording } from "./recording.ts";
import { audioSeconds, sceneStart, videoSeconds, videos, voiceStart } from "./scenes.ts";
import { type Track, Video, type VideoProps } from "./video.tsx";

const FPS = 30;

/** Finds what is recorded and spoken so far: a missing scene or line leaves a gap, no error. */
const tracksOf: CalculateMetadataFunction<VideoProps> = async ({ props: { video } }) => {
  const tracks = video.scenes.map(async (scene, i): Promise<Track> => {
    const file = await fetch(staticFile(`recordings/${video.id}/${i + 1}/recording.json`));
    const recording: Recording | undefined = file.ok ? await file.json() : undefined;
    const src = staticFile(`voice/${video.id}-${i + 1}.mp3`);
    const voice = await fetch(src);
    const seconds = audioSeconds((await voice.arrayBuffer()).byteLength);
    return {
      start: sceneStart(video, i),
      recording,
      voice: voice.ok ? { src, at: voiceStart(scene, seconds, recording?.voiceAt) } : undefined,
    };
  });
  return { props: { video, tracks: await Promise.all(tracks) } };
};

registerRoot(() => (
  <>
    {videos.map((video) => (
      <Composition
        key={video.id}
        id={video.id}
        component={Video}
        defaultProps={{ video, tracks: [] }}
        calculateMetadata={tracksOf}
        durationInFrames={Math.round(videoSeconds(video) * FPS)}
        fps={FPS}
        {...FRAME}
      />
    ))}
  </>
));
