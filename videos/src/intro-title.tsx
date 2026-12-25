// The file an answer comes from, in large type beside the real page: setup.md in v1.3.0, install.md in
// v1.4.0, and the config of the agent after that. Each rolls into the next.
import { useCurrentFrame } from "remotion";
import { Rolling } from "./intro-letters.tsx";
import { Stand } from "./intro-parts.tsx";
import { NEAR, seenAt } from "./intro-space.ts";
import { ANSWER, CONFIG, DARK, ease, mix, OUT } from "./intro-time.ts";
import { blend, fitting, HUGE, NARROW } from "./intro-type.ts";

const LEFT = 178;
/** From here on each file is the one that is named. */
const FILES = [
  { name: "setup.md", at: OUT + 22, until: ANSWER - 4 },
  { name: "install.md", at: ANSWER - 4, until: CONFIG },
  { name: ".mcp.json", at: CONFIG, until: DARK + 200 },
];

export function Title() {
  const frame = useCurrentFrame();
  if (frame < OUT) return null;
  const size = fitting("install.md", 1500, HUGE);
  const up = ease(frame, CONFIG, 44);
  return (
    <Stand at={seenAt(0, 0)}>
      <svg
        aria-hidden="true"
        viewBox="0 0 1920 1080"
        width={1920}
        height={1080}
        style={{
          position: "absolute",
          overflow: "visible",
          transformOrigin: "0 0",
          transform: `scale(${1 / NEAR})`,
        }}
      >
        {FILES.map(({ name, at, until }) => {
          const comes = (i: number) => ease(frame, at + 1.6 * i, 34);
          const goes = (i: number) => ease(frame, until + 1.6 * i, 34);
          if (frame < at || frame > until + 70) return null;
          return (
            <Rolling
              key={name}
              text={name}
              x={mix(LEFT, 128, up)}
              foot={mix(530, 330, up)}
              size={mix(size, 0.8 * size, up)}
              // It opens to its full width as it comes.
              look={blend(NARROW, HUGE, mix(0.55, 1, ease(frame, at, 56)))}
              up={(i) => comes(i) - 1 + goes(i)}
            />
          );
        })}
      </svg>
    </Stand>
  );
}
