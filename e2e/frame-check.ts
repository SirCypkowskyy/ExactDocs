// What must never be in a frame. A recording is made of pictures of a page, so capture.ts checks the
// text of the page with each one: no picture skips it. The fictional names are listed whole; any
// other token, address, host or home folder is an error, also one that only starts like them.
const DEMO = [
  "exd_YOUR_TOKEN",
  "http://localhost:3000",
  "http://git.example.com",
  "https://github.com/SirCypkowskyy/acme-payments",
  "https://github.com/SirCypkowskyy/acme-payments.git",
  "github.com/SirCypkowskyy/ExactDocs",
  "github.com/SirCypkowskyy/acme-payments",
  "https://context7.com/schema/context7.json",
  "https://example.invalid",
  "https://api.example.invalid",
  "ghcr.io",
  "git.example.com",
  "lena@example.com",
  "recall@5",
  "/acme/store@v2.2.0",
];
// The start of a name and its end: "git.example.com." may end a sentence, "….com.org" may not.
const START = String.raw`(?<![\p{L}\p{N}_.@-])`;
const END = String.raw`(?![\p{L}\p{N}_-]|[.:@][\p{L}\p{N}_])`;
const demo = new RegExp(`${START}(${DEMO.map(RegExp.escape).join("|")})${END}`, "gu");
// A web address while it is typed, at the end of a line.
const typed = DEMO.flatMap((name) => [...name].map((_, i) => name.slice(0, i))).filter((part) =>
  part.includes("://"),
);
const typing = new RegExp(`${START}(${typed.map(RegExp.escape).join("|")})(?=\\s*$)`, "gmu");
// The lists show a token's first four characters after exd_, and stable.ts replaces those.
const shortened = new RegExp(`${START}exd_[\\w-]{4}…`, "gu");

const PATTERNS: [string, RegExp][] = [
  ["an API token", /exd_/],
  ["a key", /(?<![\p{L}\p{N}])(sk|ghp|gho|ghs|glpat|github_pat|xi)[-_][\w-]{10,}/u],
  ["an address", /[^\s@]@[\p{L}\p{N}]/u],
  ["a home folder", /([/\\]Users|\/home)[/\\][^\s/\\]/],
  ["a web address", /:\/\/[^\s/]/],
  ["a host", /[\p{L}\p{N}-]\.(com|org|net|io|dev|app|ai|eu|pl|local|lan|internal|intranet|corp|home)(?![\p{L}\p{N}_-])/iu],
  ["an IP address", /(?<![\d.])\d{1,3}(\.\d{1,3}){3}(?![\d.])/],
  ["the agent's account", /\bClaude\s*(Max|Pro|Ultra|Team|Enterprise)\b/],
];

// Upper case, lower case and digits in one long word; a commit or a container has no upper case.
// Looked for in whole lines only: joined ones make such words out of a table's cells.
const SECRET = /(?<![\w-])(?=[\w-]*[a-z])(?=[\w-]*[A-Z])(?=[\w-]*\d)[\w-]{24,}/;

/** What `text` gives away: the patterns above, and `secrets` as whole words. */
export function leaks(text: string, secrets: string[]): string[] {
  const rest = text.replace(demo, " ").replace(shortened, " ").replace(typing, " ");
  const joined = rest.replace(/\s*\n\s*/g, ""); // a terminal breaks a long word over two lines
  const names = secrets.filter(Boolean).map((secret): [string, RegExp] => {
    const word = `(?<![\\p{L}\\p{N}_])${RegExp.escape(secret)}(?![\\p{L}\\p{N}_])`;
    return [`"${secret.slice(0, 2)}…"`, new RegExp(word, "iu")];
  });
  const found = [...PATTERNS, ...names].filter(([, p]) => p.test(rest) || p.test(joined));
  return [...found.map(([name]) => name), ...(SECRET.test(rest) ? ["a secret"] : [])];
}
