import { toast } from "sonner";
import { messagesFor } from "@/shared/lib/i18n";
import { stateMessages } from "./messages";

/** The copy command, for pages served over plain HTTP, where the clipboard API does not exist. */
function copyByCommand(text: string): boolean {
  let copied = false;
  const onCopy = (event: ClipboardEvent) => {
    event.clipboardData?.setData("text/plain", text);
    event.preventDefault();
    copied = true;
  };
  document.addEventListener("copy", onCopy, { once: true, capture: true });
  document.execCommand?.("copy");
  document.removeEventListener("copy", onCopy, { capture: true });
  return copied;
}

/** Copies `text` and says `done` in a toast. A refusal is always said; resolves to whether it worked. */
export async function copyText(text: string, done?: string): Promise<boolean> {
  let copied = false;
  try {
    if (navigator.clipboard) {
      await navigator.clipboard.writeText(text);
      copied = true;
    }
  } catch {
    // Refused (no permission, the page lost focus): the command below may still work.
  }
  copied ||= copyByCommand(text);
  if (!copied) toast.error(messagesFor(stateMessages).copyFailed);
  else if (done) toast.success(done);
  return copied;
}
