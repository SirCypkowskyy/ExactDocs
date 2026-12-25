import { highlight } from "./highlight";

/** `started` when the grammar is there and the work begins, then the markup, if there is any. */
export type Reply = "started" | { markup: string | undefined };

const reply = (message: Reply) => self.postMessage(message);

self.onmessage = async ({ data }: MessageEvent<{ code: string; language: string }>) => {
  const markup = await highlight(data.code, data.language, () => reply("started")).catch(
    () => undefined, // the grammar did not load
  );
  reply({ markup });
};
