import { useRef } from "react";
import { useMessages } from "@/shared/lib/i18n";
import { Code } from "@/shared/ui/code/code";
import type { Budget } from "@/shared/ui/code/limits";
import { messages } from "../messages";
import { LANGUAGE_LABELS } from "./constants/markdown";
import { CopyButton } from "./copy-button";

/** The name shown above a block: a known language in full, anything else as written, `plain` for none. */
const languageLabel = (language: string | undefined, plain: string) =>
  language
    ? Object.hasOwn(LANGUAGE_LABELS, language.toLowerCase())
      ? LANGUAGE_LABELS[language.toLowerCase()]
      : language
    : plain;

/** A fenced block: the language, a copy button, and the code; past the article's budget it stays plain. */
export function CodeBlock({
  code,
  language,
  budget,
}: {
  code: string;
  language?: string | undefined;
  budget?: Budget | undefined;
}) {
  const t = useMessages(messages).render;
  const pre = useRef<HTMLPreElement>(null);
  const text = code.replace(/\n$/, "");
  return (
    <figure className="doc-code">
      <figcaption>
        <span>{languageLabel(language, t.plainText)}</span>
        <CopyButton text={text} target={pre} />
      </figcaption>
      {/* A scrollable region has to be reachable by keyboard. */}
      {/* biome-ignore lint/a11y/noNoninteractiveTabindex: scrollable code */}
      <pre ref={pre} tabIndex={0}>
        <Code code={code} language={language} budget={budget} />
      </pre>
    </figure>
  );
}
