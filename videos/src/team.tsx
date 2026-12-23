// The fifth video: accounts and roles, sharing, and the jobs.
import { Film } from "./film.tsx";
import { film } from "./team-cues.ts";

export const Team = ({ music }: { music: boolean }) => (
  <Film id="team" timeline={film} music={music} lamp={{ x: 720, y: 484 }} />
);
