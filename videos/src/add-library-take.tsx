// The sample of the full-frame look: scenes 2 to 5 of `add-library` as one take.
import { back, CUES, down, LINES, LOOKS, note, paste, STAYS, TAKE } from "./add-library-cues.ts";
import { Film } from "./film.tsx";
import { Guard } from "./guard.tsx";
import { captionsOf, frames, pagesOf } from "./scenes.ts";
import { Music, type SoundName } from "./sound.tsx";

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
