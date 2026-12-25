/** After these a command starts: `then docker run`, `do git pull`. */
export const KEYWORDS = "if|then|else|elif|fi|time|while|until|do|done|esac|coproc|function".split(
  "|",
);

/** They run the command that follows them, so that one is a program too. */
export const WRAPPERS = "sudo|uvx|npx|bunx|exec|env|nohup|xargs|command|builtin".split("|");

/** Common programs whose first word is an argument, like the shell's own commands: `grep error`. */
export const WITHOUT_SUBCOMMANDS =
  "awk|bash|curl|diff|egrep|find|grep|gunzip|gzip|jq|less|man|more|nano|node|open|perl|ping|psql|python|python3|rsync|ruby|scp|sed|sh|ssh|tar|unzip|vi|vim|watch|wget|xargs|zip|zsh".split(
    "|",
  );

/** Subcommands that take one more: `docker compose up`, `claude mcp add`, `exactdocs user create`. */
export const GROUPS =
  "auth|compose|config|container|image|issue|mcp|models|network|pip|pr|release|remote|repo|secret|stash|tool|user|volume".split(
    "|",
  );

/** Where a word ends. */
export const WORD_END = String.raw`(?=[\s;&|)]|$)`;

/** A program, by name or by path: `docker`, `./gradlew`, `/usr/bin/env`. */
export const PROGRAM = String.raw`(?:[~.]*\/)?[a-z_][\w./+-]*`;
