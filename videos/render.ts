// Renders videos and their captions into out/, for YouTube: `just videos [video...]`. Every scene
// has to be recorded and spoken; `pnpm render <video> out/draft.mp4` renders what there is.
import { execFileSync, spawnSync } from "node:child_process";
import { existsSync, mkdirSync, readFileSync, rmSync, statSync, writeFileSync } from "node:fs";
import type { Recording } from "./src/recording.ts";
import { audioSeconds, captions, PAUSE, videos, voice, voiceStart } from "./src/scenes.ts";
import { lineOf } from "./voice.ts";

// The voice track is near -22.5 LUFS in stereo, and the web expects about -16: one gain for all
// videos, and a limiter for the few peaks it would lift over full scale (it leaves the rest as is).
const LOUDNESS = "volume=6.5dB,alimiter=limit=0.84:level=false";
const EARLY = 0.5; // seconds a line may start before what it is about shows
const MAX_PEAK = -1; // dBTP

const ids = process.argv.slice(2);
const unknown = ids.filter((id) => !videos.some((video) => video.id === id));
if (unknown.length) throw new Error(`no such video: ${unknown.join(", ")}`);

process.chdir(import.meta.dirname);
mkdirSync("out", { recursive: true });
for (const video of videos.filter(({ id }) => !ids.length || ids.includes(id))) {
  const missing = video.scenes.flatMap((_, i) =>
    [`recordings/${video.id}/${i + 1}/recording.json`, `voice/${video.id}-${i + 1}.mp3`].filter(
      (file) => !existsSync(`public/${file}`),
    ),
  );
  if (missing.length) throw new Error(`${video.id} is not complete:\n${missing.join("\n")}`);
  const made = JSON.parse(readFileSync("public/voice/lines.json", "utf-8"));
  const old = video.scenes.flatMap((scene, i) =>
    made[`${video.id}-${i + 1}`] === lineOf(scene, voice).made ? [] : [i + 1],
  );
  if (old.length) throw new Error(`${video.id}: run \`pnpm voice\`, scenes ${old} were edited`);
  const lines = video.scenes.map((scene, i) => {
    const recording: Recording = JSON.parse(
      readFileSync(`public/recordings/${video.id}/${i + 1}/recording.json`, "utf-8"),
    );
    const seconds = audioSeconds(statSync(`public/voice/${video.id}-${i + 1}.mp3`).size);
    const at = voiceStart(scene, seconds, recording.voiceAt);
    if (at + seconds + PAUSE > scene.seconds + 1e-6 || at < (recording.voiceAt ?? 0) - EARLY) {
      throw new Error(`${video.id} ${i + 1} is too short for its line: lengthen it in scenes.json`);
    }
    return { at, seconds };
  });

  const quiet = `out/${video.id}-quiet.mp4`;
  const file = `out/${video.id}.mp4`;
  execFileSync("pnpm", ["render", video.id, quiet], { stdio: "inherit" });
  const audio = ["-af", LOUDNESS, "-c:a", "aac", "-b:a", "192k"];
  execFileSync("ffmpeg", ["-v", "error", "-y", "-i", quiet, "-c:v", "copy", ...audio, file]);
  rmSync(quiet);
  writeFileSync(`out/${video.id}.srt`, captions(video, lines));

  const measure = ["-hide_banner", "-nostats", "-i", file, "-af", "ebur128=peak=true"];
  const report = spawnSync("ffmpeg", [...measure, "-f", "null", "-"], { encoding: "utf-8" }).stderr;
  const last = (label: string) =>
    Number(report.match(new RegExp(`.*${label}:\\s+(-?[\\d.]+)`, "s"))?.[1]);
  console.log(`${file}: ${last("I")} LUFS, peak ${last("Peak")} dBTP`);
  if (!(last("Peak") <= MAX_PEAK)) throw new Error("the voice track clips: lower the gain");
}
