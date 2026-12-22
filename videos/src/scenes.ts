// What Helen says and when: the lines and the length of each scene are in ../scenes.json, the time
// of each word in ../words.json. The compositions, the captions and the voice script read them here.
import type { Caption } from "@remotion/captions";
import data from "../scenes.json" with { type: "json" };
import aligned from "../words.json" with { type: "json" };

export const FPS = 60;

export interface Scene {
  /** The spoken line, spelled for reading; `spoken()` spells it for the voice. */
  voice: string;
  seconds: number;
  /** When the line starts in its scene; after half a second if not set. */
  voiceAt?: number;
  /** Of the scenes that are not redesigned yet: the old callout, and how long its actions take. */
  callout?: string;
  action?: number;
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
export const INTRO = 4.75;
export const OUTRO = 4.2;

/** Bitrate of the voice files in kbit/s. It is constant, so a file's size gives its length. */
export const BITRATE = 128;
export const audioSeconds = (bytes: number) => (bytes * 8) / (BITRATE * 1000);

/** The line as the voice should say it: "v1.3.0" is "version one point three". */
export const spoken = (text: string) =>
  Object.entries(data.say)
    .sort(([a], [b]) => b.length - a.length)
    .reduce((line, [written, said]) => line.replaceAll(written, said), text);

const words = aligned as unknown as Record<string, [word: string, start: number, end: number][]>;

export const videoOf = (id: string) => {
  const video = videos.find((v) => v.id === id);
  if (!video) throw new Error(`scenes.json has no video ${id}`);
  return video;
};

/** The scene a line belongs to: "setup-1" is the first scene of `setup`. */
export function sceneOf(line: string): Scene {
  const [, id, number] = line.match(/^(.+)-(\d+)$/) ?? [];
  const scene = videoOf(id).scenes[Number(number) - 1];
  if (!scene) throw new Error(`there is no line ${line}`);
  return scene;
}

export const frames = (seconds: number) => Math.round(seconds * FPS);
/** How long the scene of a line is, in frames. */
export const length = (line: string) => frames(sceneOf(line).seconds);
export const voiceFrame = (line: string) => frames(sceneOf(line).voiceAt ?? PAUSE);

/** The frame of the scene in which Helen starts to say `word`; its first time in the line. */
export function said(line: string, word: string): number {
  const found = words[line].find(([w]) => w.replace(/[.,]$/, "") === word);
  if (!found) throw new Error(`${line} doesn't say "${word}"`);
  return voiceFrame(line) + frames(found[1]);
}

export interface Spoken {
  line: string;
  /** The first frame of her voice. */
  at: number;
}
/** The lines of a video, in the frames of its film: that starts when the intro is over. */
export const linesOf = (video: VideoData): Spoken[] =>
  video.scenes.map((scene, i) => ({
    line: `${video.id}-${i + 1}`,
    at: frames(sceneStart(video, i) - INTRO + (scene.voiceAt ?? PAUSE)),
  }));
/** Frames of the film of video `id`: when she starts to say `word` of a scene, and when a scene starts. */
export function timesOf(id: string) {
  const video = videoOf(id);
  const lines = linesOf(video);
  return {
    at(scene: number, word: string) {
      const { line, at } = lines[scene - 1];
      return at + said(line, word) - voiceFrame(line);
    },
    scene: (number: number) => frames(sceneStart(video, number - 1) - INTRO),
  };
}

/** Whether she speaks at `frame` of the scene: the effects are quieter then. */
export const speaks = (line: string, frame: number) =>
  words[line].some(([, start, end]) => {
    const at = (frame - voiceFrame(line)) / FPS;
    return at > start - 0.15 && at < end + 0.15;
  });

/** How much softer an effect is at `frame` of the film of video `id`, in decibels. */
export const quiet = (id: string, frame: number) =>
  linesOf(videoOf(id)).some(({ line, at }) => speaks(line, frame - at + voiceFrame(line))) ? 5 : 0;

/** The words of a line with their times, a page for each sentence. */
export const captionsOf = (line: string, startsAt = 0): Caption[] =>
  words[line].map(([word, start, end], i) => ({
    text: i && !/[.?!]$/.test(words[line][i - 1][0]) ? ` ${word}` : word,
    startMs: startsAt + start * 1000,
    endMs: startsAt + end * 1000,
    timestampMs: null,
    confidence: null,
    pageBreakAfter: /[.?!]$/.test(word),
  }));

/** `captions` cut into its pages: the sentences. */
export function pagesOf(captions: Caption[]): Caption[][] {
  const pages: Caption[][] = [[]];
  for (const caption of captions) {
    pages.at(-1)?.push(caption);
    if (caption.pageBreakAfter) pages.push([]);
  }
  return pages.filter((page) => page.length);
}

/** When scene `index` (0 for the first) starts in its video, in seconds. */
export const sceneStart = (video: VideoData, index: number) =>
  INTRO + video.scenes.slice(0, index).reduce((sum, scene) => sum + scene.seconds, 0);

export const videoSeconds = (video: VideoData) => sceneStart(video, video.scenes.length) + OUTRO;

/** The sentences of a video for its .srt: one caption each, in the video's time. */
export const sentences = (video: VideoData): Caption[] =>
  video.scenes.flatMap((scene, i) =>
    pagesOf(
      captionsOf(`${video.id}-${i + 1}`, (sceneStart(video, i) + (scene.voiceAt ?? PAUSE)) * 1000),
    ).map((page) => ({
      ...page[0],
      text: page.map((word) => word.text).join(""),
      endMs: (page.at(-1) as Caption).endMs,
    })),
  );

/** When she speaks in a video, in frames, for the music under it. */
export const spokenAt = (video: VideoData): [from: number, to: number][] =>
  sentences(video).map(({ startMs, endMs }) => [frames(startMs / 1000), frames(endMs / 1000)]);
