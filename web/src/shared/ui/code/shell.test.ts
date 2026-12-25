import hljs from "highlight.js/lib/core";
import bash from "highlight.js/lib/languages/bash";
import { describe, expect, it } from "vitest";
import { MAX_BLOCK } from "./constants/limits";
import { highlight } from "./highlight";

/** The markup with `<scope:text>` for each span, which reads better in an expectation. */
const short = (markup: string | undefined) =>
  markup
    ?.replace(/<span class="hljs-(\w+)[^"]*">/g, "‹$1:")
    .replace(/<\/span>/g, "›")
    .replace(/&quot;/g, '"')
    .replace(/&#x27;/g, "'")
    .replace(/&lt;/g, "<")
    .replace(/&gt;/g, ">")
    .replace(/&amp;/g, "&");
const colours = async (code: string, language = "sh") => short(await highlight(code, language));

describe("commands", () => {
  it.each([
    [
      "docker run --rm -p 8080:8080 registry.acme.invalid/payments:1.4",
      "‹built_in:docker run› ‹keyword:--rm› ‹keyword:-p› ‹string:8080:8080› ‹string:registry.acme.invalid/payments:1.4›",
    ],
    [
      "git clone https://example.invalid/acme/payments.git",
      "‹built_in:git clone› ‹string:https://example.invalid/acme/payments.git›",
    ],
    [
      "uvx exactdocs serve --port 3000",
      "‹built_in:uvx› ‹built_in:exactdocs serve› ‹keyword:--port› 3000",
    ],
    [
      "pip install -e 'payments[all]'  # editable",
      "‹built_in:pip install› ‹keyword:-e› ‹string:'payments[all]'›  ‹comment:# editable›",
    ],
    [
      'claude mcp add --transport http docs https://a.invalid/mcp --header "X: $TOKEN"',
      '‹built_in:claude mcp add› ‹keyword:--transport› http docs ‹string:https://a.invalid/mcp› ‹keyword:--header› ‹string:"X: ‹variable:$TOKEN›"›',
    ],
    [
      "cat a.log | grep -i error > out.txt 2>&1",
      "‹built_in:cat› a.log | ‹built_in:grep› ‹keyword:-i› error > out.txt 2>&1",
    ],
    [
      "docker run \\\n  --name db \\\n  postgres:18\ndocker ps",
      "‹built_in:docker run› \\\n  ‹keyword:--name› db \\\n  ‹string:postgres:18›\n‹built_in:docker ps›",
    ],
    [
      `sudo apt update && \\\n  A=1 ./run.sh $HOME \${B:-x}`,
      `‹built_in:sudo› ‹built_in:apt update› && \\\n  A=1 ‹built_in:./run.sh› ‹title:$HOME› ‹title:\${B:-x}›`,
    ],
    [
      "ID=$(docker ps -q | head -1)",
      "ID=$(‹built_in:docker ps› ‹keyword:-q› | ‹built_in:head› ‹keyword:-1›)",
    ],
  ])("%s", async (code, expected) => {
    expect(await colours(code)).toBe(expected);
  });

  it("are the same for every shell name", async () => {
    const expected = await colours("docker run --rm x");
    for (const name of ["bash", "shell", "zsh", "console"])
      expect(await colours("docker run --rm x", name)).toBe(expected);
  });
});

describe("a session", () => {
  it("colours the lines with a prompt, and what continues them, but not their output", async () => {
    const code =
      "$ docker ps\nCONTAINER ID   IMAGE\n3f2a  acme/payments:1.4\n(venv) me@host:~/app$ git pull \\\n    --rebase\ngit is up to date\nroot@host:/# ls";
    expect(await colours(code, "console")).toBe(
      "‹meta:$ ›‹built_in:docker ps›\nCONTAINER ID   IMAGE\n3f2a  acme/payments:1.4\n‹meta:(venv) me@host:~/app$ ›‹built_in:git pull› \\\n    ‹keyword:--rebase›\ngit is up to date\n‹meta:root@host:/# ›‹built_in:ls›",
    );
  });
  it("is not what a comment after a path makes", async () => {
    expect(await colours("./run.sh # now\nls")).toBe(
      "‹built_in:./run.sh› ‹comment:# now›\n‹built_in:ls›",
    );
  });
});

const SCRIPT = `#!/usr/bin/env bash
set -euo pipefail
# TODO: check the port
if [ -f "$file" ] && [[ $x == *.md || -n $y ]]; then
  echo "found $file"
elif ! grep -q foo notes.txt; then
  exit 1
else
  cat <<EOF > app.conf
server { listen 80; }
docker run
EOF
fi
for name in one two; do
  rm -rf "$name"
done
while read -r line; do printf '%s' "$line"; done
case "$1" in
  start) sleep 1 ;;
esac
deploy() {
  local n=$((1 + 2))
  true
}
`;

/** Each coloured piece as `scope@offset:text`, without the two scopes the theme leaves in ink. */
function pieces(markup: string): string[] {
  const found: string[] = [];
  const open: { scope: string; from: number }[] = [];
  let text = "";
  for (const part of markup.split(/(<[^>]*>)/)) {
    const scope = /^<span class="([^"]*)">$/.exec(part)?.[1];
    if (scope) open.push({ scope, from: text.length });
    else if (part === "</span>") {
      const { scope, from } = open.pop() ?? { scope: "", from: 0 };
      if (!/hljs-(attr|variable)/.test(scope)) found.push(`${scope}@${from}:${text.slice(from)}`);
    } else text += part;
  }
  return found;
}

describe("a script", () => {
  it("keeps every colour highlight.js gives it", async () => {
    hljs.registerLanguage("stock", bash);
    const stock = pieces(hljs.highlight(SCRIPT, { language: "stock" }).value);
    expect(stock.length).toBeGreaterThan(30);
    expect(pieces((await highlight(SCRIPT, "bash")) ?? "")).toEqual(expect.arrayContaining(stock));
  });
  it("reads a quoted heredoc as text", async () => {
    expect(await colours("cat <<'EOF'\ndocker run\nEOF\nls")).toBe(
      "‹built_in:cat› <<‹string:'EOF'\ndocker run\nEOF›\n‹built_in:ls›",
    );
  });
});

describe("a hostile block", () => {
  it.each([
    ["#", " "],
    ["a", "#"],
    ["", "a.a/a:"],
    ["", "$("],
    ["", "${"],
    ["", '"$('],
    ["", "<<a\n"],
    ["", "a@b"],
    ["", "[[ "],
    ["", "docker compose "],
    ["$ ", "a "],
    ["$ x <<a\n", "b\n"],
  ])("%j and then %j again and again takes no more than a moment", async (head, unit) => {
    const code = head + unit.repeat((MAX_BLOCK - head.length) / unit.length);
    const started = performance.now();
    expect(await highlight(code, "bash")).toBeDefined();
    // Under 100 ms on a laptop; the limit leaves room for a busy CI runner.
    expect(performance.now() - started).toBeLessThan(1500);
  });
});
