// Checks every rendered frame, and stops the render: nothing leaves the frame, no text leaves its
// panel, nothing lies on a headline, a caption or the lockup, and no text is under 30 pixels.
import { type ReactNode, useLayoutEffect, useRef } from "react";
import {
  AbsoluteFill,
  cancelRender,
  continueRender,
  delayRender,
  getRemotionEnvironment,
  useCurrentFrame,
} from "remotion";

const SMALLEST = 30;

interface Found {
  role: string;
  name: string;
  box: DOMRect;
}

/** How visible an element is, with everything it is in. */
function opacity(element: Element | null): number {
  let all = 1;
  for (let e = element; e; e = e.parentElement) all *= Number(getComputedStyle(e).opacity);
  return all;
}

/** The box of an element's text, or of the element if it has none. */
function boxOf(element: Element): DOMRect {
  if (element instanceof SVGElement || element.getAttribute("data-role") === "object") {
    return element.getBoundingClientRect();
  }
  const range = document.createRange();
  range.selectNodeContents(element);
  return range.getBoundingClientRect();
}

export function problems(root: Element): string[] {
  const { left, top, width } = root.getBoundingClientRect();
  const scale = width / 1920;
  const found: string[] = [];
  const seen: Found[] = [];
  for (const element of root.querySelectorAll("[data-role]")) {
    const role = element.getAttribute("data-role") ?? "";
    const box = boxOf(element);
    // What still comes or goes may pass over something.
    if (!box.width || opacity(element) < (role === "lockup" ? 0.7 : 0.3)) continue;
    const name = `${role} "${(element.textContent ?? "").trim().replace(/\s+/g, " ").slice(0, 30)}"`;
    const [x, y] = [(box.x - left) / scale, (box.y - top) / scale];
    const [right, bottom] = [x + box.width / scale, y + box.height / scale];
    if (x < -1 || y < -1 || right > 1921 || bottom > 1081) found.push(`${name} leaves the frame: ${[x, y, right, bottom].map(Math.round)}`);
    if (role !== "object" && role !== "lockup") {
      if (Number.parseFloat(getComputedStyle(element).fontSize) < SMALLEST) {
        found.push(`${name} is under ${SMALLEST} pixels`);
      }
      const panel = element.closest('[data-role="object"]')?.getBoundingClientRect();
      if (panel && (box.right > panel.right + 1 || box.bottom > panel.bottom + 1)) {
        found.push(`${name} leaves its panel`);
      }
    }
    if (role !== "text") seen.push({ role, name, box });
  }
  for (const [i, a] of seen.entries()) {
    for (const b of seen.slice(i + 1)) {
      if (a.role === b.role) continue;
      const apart =
        a.box.right <= b.box.left ||
        b.box.right <= a.box.left ||
        a.box.bottom <= b.box.top ||
        b.box.bottom <= a.box.top;
      if (!apart) found.push(`${a.name} lies on ${b.name}`);
    }
  }
  return found;
}

/** `skip` has frames in which something is meant to pass over something else: [from, to]. */
export function Guard({ children, skip = [] }: { children: ReactNode; skip?: [number, number][] }) {
  const root = useRef<HTMLDivElement>(null);
  const frame = useCurrentFrame();
  useLayoutEffect(() => {
    if (skip.some(([from, to]) => frame >= from && frame <= to)) return;
    // The first frames of a tab are drawn before it has its size.
    const handle = delayRender(`Checking frame ${frame}`);
    const check = () => {
      if (!root.current?.offsetWidth) {
        waiting = requestAnimationFrame(check);
        return;
      }
      const [first] = problems(root.current);
      if (first && getRemotionEnvironment().isRendering) {
        cancelRender(new Error(`frame ${frame}: ${first}`));
      } else if (first) console.warn(`frame ${frame}: ${first}`);
      continueRender(handle);
    };
    let waiting = requestAnimationFrame(check);
    return () => {
      cancelAnimationFrame(waiting);
      continueRender(handle);
    };
  });
  return (
    <AbsoluteFill ref={root} style={{ background: "#0e0e10" }}>
      {children}
    </AbsoluteFill>
  );
}
