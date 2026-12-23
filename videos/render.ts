// Renders videos and their captions into out/, for YouTube: `just videos [video...]`, all of
// them without a name. `--draft` is 1080p instead of 4K, `--no-music` leaves out the music
// bed, `--concurrency=4` keeps a busy computer usable.
import { execFileSync, spawnSync } from "node:child_process";
import { existsSync, mkdirSync, readFileSync, rmSync, statSync, writeFileSync } from "node:fs";
import { serializeSrt } from "@remotion/captions";
import { audioSeconds, PAUSE, sentences, videos, voice } from "./src/scenes.ts";
import { lineOf } from "./voice.ts";

// The voice is near -22.5 LUFS in stereo, and the web expects about -16: one gain for the whole mix
// (LIFT in src/sound.tsx), and a limiter for the few peaks it would lift over full scale.
const LOUDNESS = "volume=6.5dB,alimiter=limit=0.84:level=false";
const MAX_PEAK = -1; // dBTP

const flags = process.argv.slice(2).filter((arg) => arg.startsWith("--"));
const asked = process.argv.slice(2).filter((arg) => !arg.startsWith("--"));
const ids = asked.length ? asked : videos.map(({ id }) => id);

process.chdir(import.meta.dirname);
mkdirSync("out", { recursive: true });
const made = JSON.parse(readFileSync("public/voice/lines.json", "utf-8"));
for (const id of ids) {
  const number = videos.findIndex((video) => id === video.id) + 1;
  const video = videos[number - 1];
  if (!video) throw new Error(`no such video: ${id}`);
  for (const [i, scene] of video.scenes.entries()) {
    const line = `${video.id}-${i + 1}`;
    const file = `public/voice/${line}.mp3`;
    if (!existsSync(file) || made[line] !== lineOf(scene, voice).made) {
      throw new Error(`${line} is not spoken, or was edited since: run \`pnpm voice\``);
    }
    const seconds = audioSeconds(statSync(file).size);
    // `pnpm check` wants the pause after her last word; the file has silence of its own after it.
    if ((scene.voiceAt ?? PAUSE) + seconds > scene.seconds) {
      throw new Error(`${line} is too short for its line: lengthen it in scenes.json`);
    }
  }

  const name = `out/${number}-${id}${flags.includes("--no-music") ? "-no-music" : ""}`;
  const quiet = `${name}-quiet.mov`; // with its sound as it was mixed, not encoded twice
  const options = ["--codec=h264", "--audio-codec=pcm-16", "--crf=14"];
  if (!flags.includes("--draft")) options.push("--scale=2");
  options.push(...flags.filter((flag) => flag.startsWith("--concurrency=")));
  if (flags.includes("--no-music")) options.push(`--props=${JSON.stringify({ music: false })}`);
  execFileSync("pnpm", ["render", id, quiet, ...options], { stdio: "inherit" });
  const audio = ["-af", LOUDNESS, "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart"];
  execFileSync("ffmpeg", ["-v", "error", "-y", "-i", quiet, "-c:v", "copy", ...audio, `${name}.mp4`]);
  rmSync(quiet);
  const lines = sentences(video).map((sentence) => [sentence]);
  writeFileSync(`out/${number}-${id}.srt`, serializeSrt({ lines }));

  const measure = ["-hide_banner", "-nostats", "-i", `${name}.mp4`, "-af", "ebur128=peak=true"];
  const report = spawnSync("ffmpeg", [...measure, "-f", "null", "-"], { encoding: "utf-8" }).stderr;
  const last = (label: string) =>
    Number(report.match(new RegExp(`.*${label}:\\s+(-?[\\d.]+)`, "s"))?.[1]);
  console.log(`${name}.mp4: ${last("I")} LUFS, peak ${last("Peak")} dBTP`);
  if (!(last("Peak") <= MAX_PEAK)) throw new Error("the voice track clips: lower the gain");
}
