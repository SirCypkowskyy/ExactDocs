// The third video: the reader, one search over every library, and the playground.
import { Film } from "./film.tsx";
import { film } from "./read-search-cues.ts";

export const ReadSearch = ({ music }: { music: boolean }) => (
  <Film id="read-search" timeline={film} music={music} lamp={{ x: 501, y: 378 }} />
);
