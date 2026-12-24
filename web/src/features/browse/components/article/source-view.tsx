import { useRef } from "react";
import { useMessages } from "@/shared/lib/i18n";
import { messages } from "../../messages";
import { CopyButton } from "../../render/copy-button";

/** The file as stored, set as text, with a button to copy all of it. */
export function SourceView({
  text,
  large,
  onRender,
}: {
  text: string;
  large: boolean;
  onRender: () => void;
}) {
  const t = useMessages(messages).article;
  const pre = useRef<HTMLPreElement>(null);
  return (
    <section aria-label={t.sourceText} className="mt-5">
      {large && (
        <p className="doc-notice">
          {t.largeFile(Math.round(text.length / 1000))}{" "}
          <button
            type="button"
            onClick={onRender}
            className="cursor-pointer underline underline-offset-4"
          >
            {t.renderAnyway}
          </button>
        </p>
      )}
      <div className="rounded-lg bg-code">
        <div className="flex justify-end px-1.5 pt-0.5 text-small text-muted-foreground">
          <CopyButton text={text} target={pre} what="file" />
        </div>
        <pre
          ref={pre}
          // biome-ignore lint/a11y/noNoninteractiveTabindex: a scrollable text must be reachable by keyboard
          tabIndex={0}
          className="overflow-x-auto px-4 pb-4 font-mono text-mono leading-[1.7] break-words whitespace-pre-wrap outline-none [tab-size:4] focus-visible:ring-2 focus-visible:ring-ring sm:px-6 sm:pb-6"
        >
          {text}
        </pre>
      </div>
    </section>
  );
}
