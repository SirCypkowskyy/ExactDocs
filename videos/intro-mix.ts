// Puts the music and the sounds under the picture of the promotional film, with the chosen
// sounds and without any, without rendering it again: `node intro-mix.ts <picture> <music> <sounds> <out>`.
// The picture is the film rendered with --muted. The choice of sounds is in src/intro-sounds.ts.
import { execFileSync, spawnSync } from "node:child_process";
import { readFileSync } from "node:fs";
import {
  type Choice,
  LEAD,
  loudness,
  MOMENTS,
  type Name,
  pressesOf,
  SETS,
  TAPS,
} from "./src/intro-sounds.ts";
import { END } from "./src/intro-time.ts";

export const RATE = 48_000;
const FRAME = RATE / 60;
const STEREO = ["-f", "f32le", "-ar", String(RATE), "-ac", "2"];
const BIG = { maxBuffer: 1 << 28 };

/** Left and right by turns. */
export function load(file: string): Float32Array {
  const bytes = execFileSync("ffmpeg", ["-v", "error", "-i", file, ...STEREO, "-"], BIG);
  return new Float32Array(new Uint8Array(bytes).buffer);
}

const gain = (decibels: number) => 10 ** (decibels / 20);

/** The music, as loud as the film has it. */
export function bed(music: string): Float32Array {
  const mix = new Float32Array(Math.round(END * FRAME) * 2);
  const notes = load(music).subarray(0, mix.length);
  for (const [i, note] of notes.entries()) mix[i] = note * loudness(Math.floor(i / 2) / FRAME);
  return mix;
}

/** When `name` is heard. Keys are also heard in the recordings of the agents, where they were pressed. */
export function timesOf(name: Name): number[] {
  const own = MOMENTS[name].at;
  if (name !== "keys") return own;
  const recorded = (["claude", "codex"] as const).flatMap((agent) => {
    const file = `${import.meta.dirname}/public/terminals/${agent}-screens.json`;
    return pressesOf(agent, JSON.parse(readFileSync(file, "utf-8")));
  });
  return [...own, ...recorded].sort((a, b) => a - b);
}

/** Adds the sound `name` to `mix` at all of its frames. */
export function place(mix: Float32Array, name: Name, version: number, sounds: string) {
  const file = load(`${sounds}/${name}-${version}.wav`);
  const { level } = MOMENTS[name];
  for (const [i, frame] of timesOf(name).entries()) {
    let [part, loud] = [file, gain(level)];
    if (name === "keys") {
      // Never the same press twice in a row, and no two of them equally loud.
      const from = Math.round(((i * 5) % TAPS.count) * TAPS.apart * RATE);
      part = file.subarray(2 * from, 2 * (from + Math.round((LEAD + 0.3) * RATE)));
      if (from) part = part.map((value, k) => (k < 2 * (LEAD - 0.03) * RATE ? 0 : value));
      loud *= gain([0, -2.5, -1, -3.5, -0.5, -2, -4][i % 7]);
    }
    const start = 2 * Math.round(frame * FRAME - LEAD * RATE);
    for (let k = Math.max(0, -start); k < part.length && start + k < mix.length; k++) {
      mix[start + k] += loud * part[k];
    }
  }
}

export function mixed(music: Float32Array, choice: Partial<Choice>, sounds: string): Float32Array {
  const mix = music.slice();
  for (const name of Object.keys(choice) as Name[]) place(mix, name, choice[name] ?? 1, sounds);
  return mix;
}

/** The measured `label` of ffmpeg's report on `mix` after `filter`: "I" in LUFS, "Peak" in dBTP. */
export function measured(mix: Float32Array, filter: string, label: "I" | "Peak"): number {
  const args = ["-hide_banner", "-nostats", ...STEREO, "-i", "-", "-af", filter, "-f", "null", "-"];
  const input = new Uint8Array(mix.buffer, mix.byteOffset, mix.byteLength);
  const { stderr } = spawnSync("ffmpeg", args, { input, encoding: "utf-8", ...BIG });
  return Number(stderr.match(new RegExp(`.*${label}:\\s+(-?[\\d.]+)`, "s"))?.[1]);
}

/** The peaks are cut at four times the rate, where they are as high as a player makes them. */
const limited = (decibels: number) =>
  `volume=${decibels.toFixed(2)}dB,aresample=192000,alimiter=limit=0.82:level=false,aresample=${RATE}`;

/** The filter that brings `music` to -14 LUFS. All mixes get it, so the music is as loud in each. */
export function mastering(music: Float32Array): string {
  let decibels = -14 - measured(music, "ebur128", "I");
  decibels += -14 - measured(music, `${limited(decibels)},ebur128`, "I");
  return limited(decibels);
}

if (import.meta.main) {
  const [picture, music, sounds, out] = process.argv.slice(2);
  const only = bed(music);
  const master = mastering(only);
  const films: [name: string, choice: Partial<Choice>][] = [
    ["intro", SETS.a],
    ["intro-music-only", {}],
  ];
  for (const [name, choice] of films) {
    const mix = mixed(only, choice, sounds);
    const [loud, peak] = (["I", "Peak"] as const).map((label) =>
      measured(mix, `${master},ebur128=peak=true`, label),
    );
    console.log(`${name}.mp4: ${loud} LUFS, peak ${peak} dBTP`);
    if (!(peak < -1)) throw new Error("its peaks are too high");
    const video = ["-i", picture, "-map", "1:v", "-map", "0:a", "-c:v", "copy"];
    const audio = ["-af", master, "-c:a", "aac", "-b:a", "256k", "-movflags", "+faststart"];
    const args = ["-v", "error", "-y", ...STEREO, "-i", "-", ...video, ...audio];
    execFileSync("ffmpeg", [...args, `${out}/${name}.mp4`], { input: new Uint8Array(mix.buffer) });
  }
}
