// What a scene says and for how long, from ../scenes.json. The timelines, the recorder
// (e2e/videos.ts), the captions and the voice script all read it through this module.
import data from "../scenes.json" with { type: "json" };

export interface Scene {
  callout: string;
  /** The spoken line, spelled for reading; `spoken()` spells it for the voice. */
  voice: string;
  seconds: number;
  /** What happens on screen takes this long; the recorder checks it. Then the callout appears. */
  action: number;
  /** Drawn as a flat label instead of a speech bubble (the tool names of video 4). */
  label?: boolean;
}
export interface VideoData {
  id: string;
  title: string;
  /** The ID of the video on YouTube; empty until it is there. */
  youtube: string;
  scenes: Scene[];
}
export const videos: VideoData[] = data.videos;
export const voice = data.voice;

/** Silence before and after a spoken line, in seconds. */
export const PAUSE = 0.5;
const WORDS_PER_SECOND = 2.5;

export const words = (text: string) => text.split(/[\s-]+/).filter(Boolean).length;

/** How long a callout stays up: a second, and one more per 2.5 words; at least 3, in halves. */
export const calloutSeconds = (text: string) =>
  Math.max(3, Math.ceil(2 * (1 + words(text) / WORDS_PER_SECOND)) / 2);

/** Bitrate of the voice files in kbit/s. It is constant, so a file's size gives its length. */
export const BITRATE = 128;
export const audioSeconds = (bytes: number) => (bytes * 8) / (BITRATE * 1000);

/** When a line of `seconds` starts in its scene: at `wanted`, but with silence at both ends. */
export const voiceStart = (scene: Scene, seconds: number, wanted = PAUSE) =>
  Math.max(PAUSE, Math.min(wanted, scene.seconds - seconds - PAUSE));

export const voiceSeconds = (scene: Scene) => words(spoken(scene.voice)) / WORDS_PER_SECOND;

/** The line as the voice should say it: "v1.3.0" is "version one point three". */
export const spoken = (text: string) =>
  Object.entries(data.say)
    .sort(([a], [b]) => b.length - a.length)
    .reduce((line, [written, said]) => line.replaceAll(written, said), text);

export const videoSeconds = (video: VideoData) => video.scenes.reduce((s, x) => s + x.seconds, 0);

/** When scene `index` (0 for the first) starts, in seconds. */
export const sceneStart = (video: VideoData, index: number) =>
  video.scenes.slice(0, index).reduce((s, x) => s + x.seconds, 0);

const stamp = (seconds: number) =>
  new Date(Math.round(seconds * 1000)).toISOString().slice(11, 23).replace(".", ",");

/** The spoken lines as SubRip (.srt), a cue per sentence, each as long as its share of the words.
 * `lines` is when each one starts in its scene, and how long it takes. */
export function captions(video: VideoData, lines: { at: number; seconds: number }[]): string {
  const cues = video.scenes.flatMap((scene, i) => {
    let at = sceneStart(video, i) + lines[i].at;
    return scene.voice.split(/(?<=[.?!]) /).map((sentence) => {
      const from = at;
      at += (lines[i].seconds * words(spoken(sentence))) / words(spoken(scene.voice));
      return `${stamp(from)} --> ${stamp(at)}\n${sentence}\n`;
    });
  });
  return cues.map((cue, i) => `${i + 1}\n${cue}`).join("\n");
}
