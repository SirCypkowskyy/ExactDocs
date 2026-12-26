import hljs from "highlight.js/lib/core";
import { ALIASES, GRAMMARS } from "./constants/highlight";
import { MAX_BLOCK } from "./constants/limits";
import { PROMPT } from "./constants/prompt";

/** The grammar that highlights a fence's language, or undefined when there is none (plain text). */
export function grammarOf(language: string): string | undefined {
  const name = language.toLowerCase();
  const grammar = (Object.hasOwn(ALIASES, name) ? ALIASES[name] : undefined) ?? name;
  return Object.hasOwn(GRAMMARS, grammar) ? grammar : undefined;
}

/**
 * highlight.js's markup for `code`: escaped text and `<span class="hljs-…">` only. `onStart` runs
 * once the grammar has loaded.
 */
export async function highlight(
  code: string,
  language: string,
  onStart?: () => void,
): Promise<string | undefined> {
  let grammar = code.length > MAX_BLOCK ? undefined : grammarOf(language);
  // With prompts, only the lines that have one are commands; the rest is what they printed.
  if (grammar === "bash" && PROMPT.test(code)) grammar = "console";
  const load = grammar && GRAMMARS[grammar];
  if (!(grammar && load)) return undefined;
  if (!hljs.getLanguage(grammar)) hljs.registerLanguage(grammar, (await load()).default);
  onStart?.();
  return hljs.highlight(code, { language: grammar, ignoreIllegals: true }).value;
}
