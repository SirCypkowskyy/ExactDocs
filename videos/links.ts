// Puts the videos that have a YouTube ID in scenes.json on their pages: `pnpm links`. It writes
// between `<!-- videos: <id> -->` and `<!-- videos: end -->`: a player in the docs (Zensical's
// `mkdocs-video` plugin, set up in zensical.toml), and in the README, where GitHub removes
// players, a still image of each video that links to it.
import { readFileSync, writeFileSync } from "node:fs";
import { type VideoData, videos } from "./src/scenes.ts";

export const PAGES = [
  "README.md",
  "docs/getting-started/index.md",
  "docs/getting-started/accounts.md",
  "docs/mcp/connect.md",
];
const ROOT = `${import.meta.dirname}/..`;
const VOICE = "The voice is AI-generated.";
const watch = (video: VideoData) => `https://www.youtube.com/watch?v=${video.youtube}`;

const player = (video: VideoData) => `
![type:video](https://www.youtube-nocookie.com/embed/${video.youtube}){ title="Video: ${video.title}" loading=lazy }

[Watch "${video.title}" on YouTube](${watch(video)}). ${VOICE}
`;

const still = (video: VideoData) => `
<a href="${watch(video)}"><img width="49%" src="https://i.ytimg.com/vi/${video.youtube}/maxresdefault.jpg" alt="Watch on YouTube: ${video.title}"></a>`;

/** `page` with the videos of `all` that are on YouTube between its markers. */
export function linked(page: string, all: VideoData[]): string {
  return page.replace(
    /(<!-- videos: (\S+) -->\n).*?(<!-- videos: end -->)/gs,
    (_, start: string, id: string, end: string) => {
      const ready = all.filter((video) => video.youtube && (id === "all" || id === video.id));
      if (!ready.length) return start + end;
      const body =
        id === "all"
          ? `${ready.map(still).join("")}\n\n<sub>Short walkthroughs on YouTube. ${VOICE}</sub>\n`
          : ready.map(player).join("");
      return `${start}${body}\n${end}`;
    },
  );
}

/** The pages whose text on disk isn't what the IDs in scenes.json give. */
export const outdated = () =>
  PAGES.map((path) => ({ path, page: readFileSync(`${ROOT}/${path}`, "utf-8") }))
    .map(({ path, page }) => ({ path, page, now: linked(page, videos) }))
    .filter(({ page, now }) => page !== now);

if (import.meta.main) {
  for (const { path, now } of outdated()) {
    writeFileSync(`${ROOT}/${path}`, now);
    console.log(`updated ${path}`);
  }
}
