// Speaks the lines of scenes.json with ElevenLabs, a file per scene, into public/voice/:
// `ELEVENLABS_API_KEY=... pnpm voice`. Only lines whose text or voice settings changed since the
// last run are sent; lines.json keeps what each file was made from. The audio stays out of git.
// API: https://elevenlabs.io/docs/api-reference/text-to-speech/convert
// The model eleven_v4 has no speed setting, so each file is measured and checked with its scene.
import { createHash } from "node:crypto";
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import {
  audioSeconds,
  BITRATE,
  PAUSE,
  type Scene,
  spoken,
  type VideoData,
  videos,
  voice,
} from "./src/scenes.ts";

/** What is sent for a line, and the hash that lines.json keeps of it. */
export function lineOf(scene: Scene, { voiceId, ...settings }: typeof voice) {
  const body = JSON.stringify({ text: spoken(scene.voice), ...settings });
  return { body, made: createHash("sha256").update(voiceId + body).digest("hex") };
}

/** Returns a message for every line that does not fit its scene. */
export async function speak(
  scripts: VideoData[],
  settings: typeof voice,
  { api, key, out }: { api: string; key: string; out: string },
): Promise<string[]> {
  mkdirSync(out, { recursive: true });
  const linesFile = `${out}/lines.json`;
  const lines: Record<string, string> = existsSync(linesFile)
    ? JSON.parse(readFileSync(linesFile, "utf-8"))
    : {};
  const long: string[] = [];
  for (const video of scripts) {
    for (const [i, scene] of video.scenes.entries()) {
      const name = `${video.id}-${i + 1}`;
      const file = `${out}/${name}.mp3`;
      const { body, made } = lineOf(scene, settings);
      if (lines[name] !== made || !existsSync(file)) {
        const response = await fetch(
          `${api}/v1/text-to-speech/${encodeURIComponent(settings.voiceId)}?output_format=mp3_44100_${BITRATE}`,
          {
            method: "POST",
            headers: { "xi-api-key": key, "content-type": "application/json" },
            body,
          },
        );
        if (!response.ok) {
          // Only the code: the message of an error can repeat the key.
          const code = (await response.json().catch(() => null))?.detail?.status;
          const known = /^[a-z_]{1,60}$/.test(code) ? code : "";
          throw new Error(`${name}: ElevenLabs answered ${response.status} ${known}`);
        }
        writeFileSync(file, Buffer.from(await response.arrayBuffer()));
        lines[name] = made; // saved line by line: a failure later does not pay for this one twice
        writeFileSync(linesFile, `${JSON.stringify(lines, null, 2)}\n`);
        console.log(`spoke ${name}`);
      }
      const seconds = audioSeconds(readFileSync(file).length);
      if (seconds > scene.seconds - 2 * PAUSE) {
        long.push(`${name}: ${seconds.toFixed(1)} s of speech in a scene of ${scene.seconds} s`);
      }
    }
  }
  return long;
}

if (import.meta.main) {
  const key = process.env.ELEVENLABS_API_KEY;
  if (!key) throw new Error("ELEVENLABS_API_KEY is not set");
  const long = await speak(videos, voice, {
    api: "https://api.elevenlabs.io",
    key,
    out: `${import.meta.dirname}/public/voice`,
  });
  if (long.length) throw new Error(`Lengthen these scenes in scenes.json:\n${long.join("\n")}`);
}
