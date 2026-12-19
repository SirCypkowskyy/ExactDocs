import hljs from "highlight.js/lib/core";
import { ALIASES, GRAMMARS } from "./constants/highlight";
import { MAX_BLOCK } from "./constants/markdown";

/** The grammar that highlights a fence's language, or undefined when there is none (plain text). */
export function grammarOf(language: string): string | undefined {
  const name = language.toLowerCase();
  const grammar = (Object.hasOwn(ALIASES, name) ? ALIASES[name] : undefined) ?? name;
  return Object.hasOwn(GRAMMARS, grammar) ? grammar : undefined;
}

/** highlight.js's markup for `code`: escaped text and `<span class="hljs-…">` only. */
export async function highlight(code: string, language: string): Promise<string | undefined> {
  const grammar = code.length > MAX_BLOCK ? undefined : grammarOf(language);
  const load = grammar && GRAMMARS[grammar];
  if (!(grammar && load)) return undefined;
  if (!hljs.getLanguage(grammar)) hljs.registerLanguage(grammar, (await load()).default);
  return hljs.highlight(code, { language: grammar, ignoreIllegals: true }).value;
}
