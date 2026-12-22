// Fetches the sound effects and the music bed into public/sounds: `pnpm sounds`. All are CC0
// (README.md lists them). Each download has to have the hash it had when its licence was read.
import { execFileSync, spawnSync } from "node:child_process";
import { createHash } from "node:crypto";
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";

const FILES = "https://opengameart.org/sites/default/files";
const KEYS = {
  url: `${FILES}/unicae_games_keyboard_soundpack_1_0.zip`,
  sha256: "935eae2fa5c3742eacdd38c4ea0e9047f3887faa0701996498492c256db1b351",
};
const CLICKS = {
  url: `${FILES}/UI_SFX_Set.zip`,
  sha256: "66026b9e39859b85964dbb3ee7a2d1fc46a6a406bb3e97c8b0defee0e25fb369",
};
const MUSIC = {
  url: `${FILES}/first_light_particles_1.mp3`,
  sha256: "b5651fd7847c6acef29255507d620b01a2213d687330a0011f38affecc75709f",
};
const OUT = `${import.meta.dirname}/public/sounds`;

/** Where the sound starts in its file, in seconds, and how much lower it is played. */
const SOUNDS: [name: string, from: typeof KEYS, file: string, start: number, pitch: number][] = [
  ...[3, 4, 8, 12, 15, 18, 25, 28].map((key, i): (typeof SOUNDS)[number] => {
    const start = [0.011, 0.01, 0, 0.014, 0.019, 0.016, 0.048, 0.015][i];
    const file = `Single Keys/keypress-${String(key).padStart(3, "0")}.wav`;
    return [`key-${i}`, KEYS, file, start, [0.94, 0.9, 0.97, 0.92, 0.95, 0.89, 0.93, 0.96][i]];
  }),
  ["enter", KEYS, "Single Keys/keypress-010.wav", 0.053, 0.8],
  ["click", CLICKS, "click1.wav", 0.006, 0.9],
  ["tick", CLICKS, "rollover2.wav", 0.021, 0.95],
  ["arrive", CLICKS, "rollover6.wav", 0.01, 1],
  ["lamp", CLICKS, "switch28.wav", 0.059, 0.85],
];

async function download({ url, sha256 }: typeof KEYS, to: string) {
  const response = await fetch(url);
  if (!response.ok) throw new Error(`${url}: ${response.status}`);
  const bytes = Buffer.from(await response.arrayBuffer());
  const hash = createHash("sha256").update(bytes).digest("hex");
  if (hash !== sha256) throw new Error(`${url} has changed: read its licence again`);
  writeFileSync(to, bytes);
}

const folder = mkdtempSync(`${tmpdir()}/sounds-`);
mkdirSync(OUT, { recursive: true });
try {
  await download(KEYS, `${folder}/keys.zip`);
  await download(CLICKS, `${folder}/clicks.zip`);
  await download(MUSIC, `${OUT}/music.mp3`);
  for (const [name, from, file, start, pitch] of SOUNDS) {
    const zip = `${folder}/${from === KEYS ? "keys" : "clicks"}.zip`;
    const input = execFileSync("unzip", ["-p", zip, file]);
    const soft = `atrim=start=${start},asetpts=PTS-STARTPTS,asetrate=44100*${pitch},aresample=48000,lowpass=f=4200`;
    const run = (filter: string, ...output: string[]) =>
      spawnSync("ffmpeg", ["-hide_banner", "-y", "-i", "-", "-af", filter, ...output], { input });
    const measured = run(`${soft},volumedetect`, "-f", "null", "-").stderr.toString();
    const peak = Number(measured.match(/max_volume: (-?[\d.]+) dB/)?.[1]);
    // Every sound peaks at -12 dBFS, so src/sound.tsx can say how loud it is in the mix.
    const { status, stderr } = run(`${soft},volume=${-12 - peak}dB`, "-ac", "2", `${OUT}/${name}.wav`);
    if (status !== 0) throw new Error(`${file}: ${stderr}`);
  }
} finally {
  rmSync(folder, { recursive: true });
}
