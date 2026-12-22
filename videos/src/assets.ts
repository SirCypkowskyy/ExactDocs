// What the compositions load before a frame is drawn: the fonts, and what e2e/capture.ts wrote.
import "@fontsource-variable/jetbrains-mono";
import "@fontsource-variable/schibsted-grotesk";
import { useEffect, useState } from "react";
import { cancelRender, continueRender, delayRender, staticFile } from "remotion";
import type { Box, Component, Line, Shot } from "./recording.ts";

export const WORDS = "'Schibsted Grotesk Variable', sans-serif";
export const MONO = "'JetBrains Mono Variable', monospace";

const fonts = delayRender("Loading the fonts");
Promise.all(
  [`600 96px ${WORDS}`, `400 36px ${WORDS}`, `400 38px ${MONO}`, `600 38px ${MONO}`].map((font) =>
    document.fonts.load(font),
  ),
).then(() => continueRender(fonts), cancelRender);

function useRecorded<T>(file: string): T | undefined {
  const [value, setValue] = useState<T>();
  const [handle] = useState(() => delayRender(`Loading ${file}`));
  useEffect(() => {
    fetch(staticFile(file))
      .then((response) => {
        if (response.ok) return response.json();
        throw new Error(`${file} is not recorded: run \`just videos-record\``);
      })
      .then((loaded) => {
        setValue(loaded);
        continueRender(handle);
      })
      .catch(cancelRender);
  }, [file, handle]);
  return value;
}

/** The lines of a recorded terminal. */
export const useTerminal = (name: string) => useRecorded<Line[]>(`terminals/${name}.json`);

/** The components of a video by name. */
export const useComponents = (video: string) =>
  useRecorded<Record<string, Component>>(`components/${video}.json`);

/** The pieces of a film by name. */
export const useFilm = (name: string) => useRecorded<Record<string, Shot>>(`films/${name}.json`);

/** Where a part of a component is in the frame, if the component is at `x`, `y` in this `scale`. */
export function partOf(component: Component, part: string, x: number, y: number, scale: number): Box {
  const box = component.parts[part];
  if (!box) throw new Error(`${component.file} has no part ${part}`);
  const [width, height] = [box.width * scale, box.height * scale];
  return { x: x + box.x * scale, y: y + box.y * scale, width, height };
}
