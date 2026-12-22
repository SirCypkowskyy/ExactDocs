// The sample of the full-frame look: scenes 2 to 5 of `add-library` as one take.
import type { Cue, Look, Stay } from "./camera.ts";
import { Film, type Spoken } from "./film.tsx";
import { Guard } from "./guard.tsx";
import { captionsOf, frames, pagesOf, said, voiceFrame } from "./scenes.ts";
import { Music, type SoundName } from "./sound.tsx";

const LINES: Spoken[] = [
  { line: "add-library-2", at: frames(0.4) },
  { line: "add-library-3", at: frames(9.1) },
  { line: "add-library-4", at: frames(18.2) },
  { line: "add-library-5", at: frames(23.6) },
];
/** The frame of the take in which she starts to say `word` of scene `scene`. */
const at = (scene: number, word: string) => {
  const line = `add-library-${scene}`;
  return LINES[scene - 2].at + said(line, word) - voiceFrame(line);
};

const code = at(2, "Code");
const copy = code + 66;
const app = copy + 54; // the cut to ExactDocs
const add = app + 66;
const field = add + 48;
const paste = at(3, "typo") - 6;
const here = at(3, "here");
const tick = at(3, "works");
const untick = at(3, "token") + 56;
const check = untick + 48;
const found = check + 38;
const down = at(4, "version") - 10;
const choose = at(4, "runs") + 6;
const preview = at(4, "have") + 34;
const paths = preview + 38;
const note = at(5, "file"); // the page has got to it
const back = at(5, "It") - 6;
export const TAKE = LINES[3].at + frames(6.8);

const CUES: Cue[] = [
  ["hub", 0],
  ["hub-hover", code - 8],
  ["hub-open", code],
  ["hub-copy-hover", copy - 12],
  ["hub-copied", copy],
  ["libraries", app],
  ["libraries-hover", add - 10],
  ["add", add],
  ["field", field],
  ["pasted", paste],
  ["check-hover", here - 8],
  ["check-leave", tick - 40],
  ["private-hover", tick - 12],
  ["private", tick],
  ["public", untick],
  ["check-again", check - 10],
  ["checking", check],
  ["found", found],
  ["to-version", down],
  ["version-hover", choose - 8],
  ["version", choose + 4],
  ["preview-hover", preview - 10],
  ["previewing", preview],
  ["paths", paths],
  ["to-note", note - 60],
  ["to-paths", back],
];
const LOOKS: Look[] = [
  { at: 0, x: 640, y: 360, zoom: 1 },
  { at: at(2, "GitHub") + 40, x: 736, y: 345, zoom: 1.5 },
  { at: app, x: 640, y: 360, zoom: 1, cut: true },
  { at: paste + 6, x: 688, y: 455, zoom: 1.5 },
  { at: choose + 70, x: 688, y: 419, zoom: 1.7 },
  { at: preview - 4, x: 640, y: 360, zoom: 1 },
  { at: note + 44, x: 688, y: 350, zoom: 1.7 },
];
const STAYS: Stay[] = [
  { at: 0, x: 1130, y: 640 },
  { at: code - 8, x: 884, y: 215, click: code },
  { at: copy - 12, x: 905, y: 340, click: copy },
  { at: app, x: 860, y: 460, cut: true },
  { at: add - 10, x: 196, y: 430, click: add },
  { at: field - 8, x: 880, y: 312, click: field },
  { at: here - 8, x: 950, y: 474 },
  { at: tick - 12, x: 361, y: 383, click: tick },
  { at: at(3, "access") + 6, x: 560, y: 462 },
  { at: untick - 10, x: 361, y: 383, click: untick },
  { at: check - 10, x: 950, y: 474, click: check },
  { at: choose - 8, x: 900, y: 386, click: choose },
  { at: preview - 10, x: 412, y: 540, click: preview },
  { at: paths + 44, x: 1110, y: 540 },
  { at: note + 44, x: 1080, y: 500 },
];
const wheel = (from: number, count: number) =>
  Array.from({ length: count }, (_, i): [SoundName, number] => ["tick", from + 12 + i * 9]);

export function AddLibraryTake({ music }: { music: boolean }) {
  const spoken = LINES.flatMap((l) =>
    pagesOf(captionsOf(l.line, (l.at / 60) * 1000)).map((page): [number, number] => [
      frames(page[0].startMs / 1000),
      frames((page.at(-1)?.endMs ?? 0) / 1000),
    ]),
  );
  return (
    <Guard>
      <Film
        name="add-library"
        cues={CUES}
        looks={LOOKS}
        stays={STAYS}
        lines={LINES}
        sounds={[["key-1", paste - 4], ["key-4", paste], ...wheel(down, 4), ...wheel(note - 60, 5), ...wheel(back, 5)]}
      />
      {music && <Music spoken={spoken} end={TAKE} />}
    </Guard>
  );
}
