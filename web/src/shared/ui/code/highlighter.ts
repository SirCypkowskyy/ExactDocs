import { TIME_LIMIT } from "./constants/limits";
import type { Reply } from "./highlight.worker";

let worker: Worker | undefined;

/**
 * highlight.js's markup for `code`, made in a worker so the page stays responsive, or undefined
 * when there is no grammar or it took longer than `limit`: then the worker is stopped, and the next
 * block gets a new one. One call at a time (`inTurn`).
 */
export function highlighted(
  code: string,
  language: string,
  limit = TIME_LIMIT,
): Promise<string | undefined> {
  return new Promise((resolve) => {
    worker ??= new Worker(new URL("./highlight.worker.ts", import.meta.url), { type: "module" });
    const current = worker;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const stop = () => {
      clearTimeout(timer);
      current.terminate();
      worker = undefined;
      resolve(undefined);
    };
    current.onerror = stop;
    current.onmessage = ({ data }: MessageEvent<Reply>) => {
      if (data === "started") {
        timer = setTimeout(stop, limit);
        return;
      }
      clearTimeout(timer);
      resolve(data.markup);
    };
    current.postMessage({ code, language });
  });
}
