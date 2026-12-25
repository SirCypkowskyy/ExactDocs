import type { HLJSApi, Language, Mode } from "highlight.js";
import bash from "highlight.js/lib/languages/bash";
import { PROMPT } from "./constants/prompt";
import {
  GROUPS,
  KEYWORDS,
  PROGRAM,
  WITHOUT_SUBCOMMANDS,
  WORD_END,
  WRAPPERS,
} from "./constants/shell";

/*
 * highlight.js's bash grammar knows builtins and keywords wherever they stand, and nothing about
 * `docker run --rm`. This one knows where a command starts: there the first word is a program, and
 * what follows, to the end of the command, are its arguments.
 *
 * The theme has a colour per role and leaves `attr` and `variable` in ink (a JSON key, a PHP
 * variable), so here flags take the scope of a keyword, variables that of a title, and URLs, images
 * and paths that of a string.
 *
 * Articles are untrusted. At a command's start some rule matches the first character that is not a
 * space, and no pattern scans the same text twice, so the time grows with the length of the block.
 */

const words = (list: readonly string[]) => `(?:${list.join("|")})${WORD_END}`;

/** What may stand where a command starts, its arguments included. */
function commands(hljs: HLJSApi): Mode[] {
  const base = bash(hljs);
  // By their order in highlight.js 11.13.0; shell.test.ts notices when it changes.
  const [shebang, anyShebang, named, arithmetic, , , , , quoted, , apostrophed, , variable] =
    base.contains as Mode[];
  const builtins = (base.keywords as { built_in: string[] }).built_in;

  const list: Mode[] = [];
  const comment: Mode = {
    scope: "comment",
    begin: /(?<!\S)#/,
    end: /$/,
    contains: [{ scope: "doctag", match: /\b(?:TODO|FIXME|NOTE|BUG|OPTIMIZE|HACK|XXX):/ }],
  };
  const heredoc: Mode = {
    begin: /(?<!<)<<-?[ \t]*(?=["'\\]?\w)/,
    starts: {
      contains: [
        hljs.END_SAME_AS_BEGIN({
          scope: "string",
          begin: /["'\\]?(\w+)/,
          end: /^[ \t]*(\w+)$/,
        }),
      ],
    },
  };
  const args: Mode[] = [
    hljs.BACKSLASH_ESCAPE, // also the end of a line that goes on in the next one
    comment,
    heredoc,
    { match: /&>>?|[<>]&/ }, // a redirection, not the end of the command
    arithmetic as Mode,
    { begin: /\$\(/, end: /\)/, contains: list },
    quoted as Mode,
    apostrophed as Mode,
    hljs.inherit(variable as Mode, { className: "title" }),
    { scope: "keyword", match: /(?<=\s)--?[A-Za-z0-9?][\w-]*/ },
    // A URL, an image, a port mapping or a path: a word with a `/` or a `:` inside.
    {
      scope: "string",
      match: /(?<![^\s=])[\w.@+~*%,-]*(?:\/|:(?=[^\s'"`;|<>()$]))[^\s'"`;|<>()$]*/,
    },
  ];
  const rest: Mode = { end: /$|(?=[;&|)])/, contains: args };

  list.push(
    shebang as Mode,
    anyShebang as Mode,
    named as Mode, // `name() {`
    comment,
    arithmetic as Mode,
    { scope: "keyword", match: words(KEYWORDS) },
    { scope: "literal", match: words(["true", "false"]) },
    {
      scope: "keyword",
      match: words(["for", "select", "case"]),
      starts: {
        ...rest,
        contains: [{ scope: "keyword", match: /(?<=\s)in(?=\s|$)/ }, ...args],
      },
    },
    { begin: /\[\[(?=\s)/, end: /\]\]|$/, contains: args },
    {
      begin: /[A-Za-z_]\w*(?:\[[^\]\s]*\])?\+?=/, // `NAME=value`, before a command or alone
      end: /$|(?=[\s;&|)])/,
      contains: [{ begin: /\(/, end: /\)/, contains: args }, ...args],
    },
    { match: /^[ \t]*[^\s()]+(?=\))/ }, // a pattern of `case`
    { match: /\\\n|[{}!](?=\s|$)/ },
    { scope: "built_in", match: words(WRAPPERS) },
    { scope: "built_in", match: words([...builtins, ...WITHOUT_SUBCOMMANDS]), starts: rest },
    {
      scope: "built_in",
      match: `${PROGRAM}(?:[ \\t]+(?:(?:${GROUPS.join("|")})[ \\t]+)?[a-z][\\w-]*)?${WORD_END}`,
      starts: rest,
    },
    { ...rest, begin: /(?=[^\s;&|()])/ }, // anything else, plain
  );
  return list;
}

/** A script, or commands without a prompt. */
export default function shell(hljs: HLJSApi): Language {
  return { name: "Shell", contains: commands(hljs) };
}

/** A session: a line with a prompt is a command, any other line is output. */
export function session(hljs: HLJSApi): Language {
  return {
    name: "Shell session",
    contains: [
      { scope: "comment", begin: /^[ \t]*#/, end: /$/ },
      { scope: "meta", begin: PROMPT, starts: { end: /$/, contains: commands(hljs) } },
    ],
  };
}
