// The real app in the promotional film: its version menu alone, which grows into the whole page, and
// the two parts that come out of the page with the answer. Places are CSS pixels of the recorded window.
import { AbsoluteFill, Img, staticFile, useCurrentFrame } from "remotion";
import { useLifts } from "./assets.ts";
import { PAGE, Part, Picture, RASTER, Roll } from "./intro-parts.tsx";
import { DROP, END, fade, glide, MENU, mix, NEWER, settle } from "./intro-time.ts";
import type { Box } from "./recording.ts";

/** What of the page is in the middle of the frame, and how large. */
interface View {
  x: number;
  y: number;
  size: number;
}
export const MENU_VIEW: View = { x: 188, y: 173.5, size: 3.1 };
const APP_VIEW: View = { x: 720, y: 405, size: 1.09 };
/** The menu comes a little closer while it is alone. */
export const menuView = (frame: number): View => ({
  ...MENU_VIEW,
  size: MENU_VIEW.size * (1 + 0.02 * fade(frame, MENU, DROP - MENU)),
});
export const onScreen = (view: View, x: number, y: number) => ({
  x: 960 + (x - view.x) * view.size,
  y: 540 + (y - view.y) * view.size,
});

/** The dot of v1.3.0 in the menu, the dot in the version control, and the version in the command. */
export const MENU_DOT = { x: 33, y: 169 };
/** The light around a dot of the app. */
export const SPOT = 23;
const CONTROL_DOT = { x: 60, y: 86 };
const DIGITS = { x: 953.6, y: 462 };
/** The last letter of the two commands, and the letter of the control that is another in v1.4.0. */
const CODE_LETTERS: Box[] = [
  { x: 814.8, y: 429, width: 8.6, height: 20 },
  { x: 957.8, y: 452, width: 8.6, height: 20 },
];
const CONTROL_LETTERS: Box[] = [{ x: 97.2, y: 77, width: 8, height: 18 }];

/** Out of the page towards us: from here, and until they are back. */
const OUT = DROP + 150;
const BACK = NEWER + 240;
/** The digit under the light turns on the beat. */
export const ANSWER = NEWER - 2;
/** The control changes first, and that is seen before the answer follows. */
export const TURN = ANSWER - 56;

export function App() {
  const frame = useCurrentFrame();
  const lifts = useLifts("intro-light");
  if (!lifts) return null;
  const { picker, code } = lifts["v1.3.0"];
  const { menu } = lifts["menu-hover"];

  const grow = glide(frame, DROP, 112);
  const drift = 1 + 0.02 * fade(frame, DROP + 60, 110) + 0.02 * fade(frame, BACK + 40, END - BACK);
  const wide = 1 / mix(1 / menuView(frame).size, 1 / APP_VIEW.size, grow);
  const view = {
    x: mix(MENU_VIEW.x, APP_VIEW.x, grow),
    y: mix(MENU_VIEW.y, APP_VIEW.y, grow),
    size: wide * drift,
  };
  const out = glide(frame, OUT, 96) - glide(frame, BACK, 100);
  /** The first version hangs at an angle. The second one is almost straight. */
  const angle = (frame < NEWER ? -9 : 3) * settle(frame, DROP + 6, 130) * (1 - out);

  const page = onScreen(view, 0, 0);
  const inset = (edge: number) => edge * (1 - grow) * RASTER;
  const seen = fade(frame, DROP, 6) * (1 - fade(out, 0.3, 0.6));
  const newer = fade(frame, TURN, 18);
  const [first, then] = [glide(frame, TURN, 30), glide(frame, ANSWER, 40)];

  /** A part on its way between its place on the page and its place in front of it. */
  const place = (box: Box, to: { x: number; y: number }, size: number) => {
    const from = onScreen(view, box.x, box.y);
    return {
      x: mix(from.x, to.x, out),
      y: mix(from.y, to.y, out),
      size: mix(view.size, size, out),
    };
  };
  const SIZE = 2.36;
  const left = 960 - (code.width * SIZE) / 2;
  const control = place(picker, { x: left, y: 344 }, SIZE);
  const block = place(code, { x: left, y: 498 }, SIZE);

  /** The menu comes around its two numbers, which are there first. */
  const alone = fade(frame, MENU + 36, 22);
  const closed = settle(frame, DROP + 88, 36);
  const corner = onScreen(view, menu.x, menu.y);
  /** The light, on the control and then on the version in the command. */
  const down = glide(frame, OUT + 76, 50) - glide(frame, BACK - 20, 48);
  /** It steps back while the control changes, and is there again for the answer. */
  const quiet = glide(frame, TURN - 16, 18) - glide(frame, ANSWER, 28);
  const inMenu = onScreen(view, MENU_DOT.x, MENU_DOT.y);
  const inControl = {
    x: control.x + (CONTROL_DOT.x - picker.x) * control.size,
    y: control.y + (CONTROL_DOT.y - picker.y) * control.size,
  };
  const inCode = {
    x: block.x + (DIGITS.x - code.x) * block.size,
    y: block.y + (DIGITS.y - code.y) * block.size,
  };
  const start = { x: mix(inMenu.x, inControl.x, closed), y: mix(inMenu.y, inControl.y, closed) };
  const light = {
    x: mix(start.x, inCode.x, down),
    y: mix(start.y, inCode.y, down),
    size: mix(SPOT * mix(view.size, control.size, closed), 86 * (1 - 0.4 * quiet), down),
  };

  return (
    <AbsoluteFill
      style={{
        transform: `perspective(2600px) rotateY(${angle}deg) rotateX(${0.35 * Math.abs(angle)}deg)`,
      }}
    >
      {/* The page's shadow, drawn in the size it is seen: a larger one gets edges. */}
      <div
        style={{
          position: "absolute",
          left: page.x + (inset(menu.x) / RASTER) * view.size,
          top: page.y + (inset(menu.y) / RASTER) * view.size,
          width: mix(menu.width, PAGE.width, grow) * view.size,
          height: mix(menu.height, PAGE.height, grow) * view.size,
          borderRadius: 14,
          boxShadow: "0 12px 34px rgb(60 52 30 / 0.12), 0 50px 110px rgb(60 52 30 / 0.20)",
          opacity: seen,
        }}
      />
      <div
        style={{
          position: "absolute",
          width: PAGE.width * RASTER,
          height: PAGE.height * RASTER,
          transformOrigin: "0 0",
          transform: `translate(${page.x}px, ${page.y}px) scale(${view.size / RASTER})`,
          opacity: seen,
        }}
      >
        <div
          style={{
            position: "absolute",
            inset: 0,
            clipPath: `inset(${inset(menu.y)}px ${inset(PAGE.width - menu.x - menu.width)}px ${inset(PAGE.height - menu.y - menu.height)}px ${inset(menu.x)}px round ${12 * RASTER}px)`,
          }}
        >
          <Picture file={frame < NEWER ? "v1.3.0" : "v1.4.0"} box={PAGE} />
          {/* The parts are not in the page while they are out of it. */}
          {out > 0 &&
            [picker, code].map((box) => (
              <div
                key={box.x}
                style={{
                  position: "absolute",
                  left: (box.x - 1) * RASTER,
                  top: (box.y - 1) * RASTER,
                  width: (box.width + 2) * RASTER,
                  height: (box.height + 2) * RASTER,
                  background: "#fff",
                }}
              />
            ))}
        </div>
      </div>
      {/* Behind the parts the page is out of focus. This copy is small, or the blur takes minutes. */}
      {out > 0 && seen > 0 && (
        <Img
          src={staticFile(`films/intro-light/${frame < NEWER ? "v1.3.0" : "v1.4.0"}.png`)}
          style={{
            position: "absolute",
            left: page.x,
            top: page.y,
            width: PAGE.width * view.size,
            borderRadius: 14,
            filter: "blur(9px)",
            opacity: fade(out, 0.02, 0.3) * seen,
          }}
        />
      )}
      {out > 0 && (
        <>
          <Part box={picker} {...control} radius={6} lift={out}>
            <Picture file="v1.3.0" box={picker} />
            <div style={{ opacity: newer }}>
              <Picture file="v1.4.0" box={picker} />
            </div>
            <Roll letters={CONTROL_LETTERS} box={picker} go={first} />
          </Part>
          <Part box={code} {...block} radius={8} lift={out}>
            <Picture file={then < 0.5 ? "v1.3.0" : "v1.4.0"} box={code} />
            {/* The edges of the scroll area leave a hairline there, which shows at this size. */}
            <div
              style={{
                position: "absolute",
                top: 33.5 * RASTER,
                width: "100%",
                height: 4 * RASTER,
                background: "#f7f6f4",
              }}
            />
            <Roll letters={CODE_LETTERS} box={code} go={then} />
          </Part>
        </>
      )}
      {closed < 1 && (
        <Part
          box={menu}
          x={corner.x}
          y={corner.y - 10 * closed}
          size={view.size}
          radius={8}
          lift={1}
          opacity={alone * (1 - closed)}
        >
          <Picture file="menu" box={menu} />
          <div style={{ opacity: fade(frame, PICK, 12) }}>
            <Picture file="menu-hover" box={menu} />
          </div>
        </Part>
      )}
      {frame >= DROP && (
        <div
          style={{
            position: "absolute",
            left: 0,
            top: 0,
            width: 104,
            height: 104,
            borderRadius: 52,
            background: "#f5c542",
            boxShadow: "0 0 30px rgb(245 197 66 / 0.3)",
            mixBlendMode: "multiply",
            opacity: 1 - 0.6 * quiet,
            transform: `translate(${light.x - 52}px, ${light.y - 52}px) scale(${light.size / 104})`,
          }}
        />
      )}
    </AbsoluteFill>
  );
}

/** The light is on v1.3.0. */
export const PICK = DROP - 62;
