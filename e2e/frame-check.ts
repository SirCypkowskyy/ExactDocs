// What must never be in a frame. A recording is made of pictures of a page, so the text of the
// page is checked before each one is taken: no picture skips it.
const PATTERNS: [string, RegExp][] = [
  // The four characters a token list shows after exd_ are replaced (stable.ts); more is a secret.
  ["an API token", /\bexd_(?!YOUR_TOKEN\b)[\w-]{5,}/],
  ["a key", /\b(sk|ghp|gho|github_pat|xi)[-_][\w-]{10,}/],
  ["an email address", /[\w.+-]+@(?!(git\.)?example\.com|[\w.-]+\.invalid)[\w-]+\.\w+/],
  ["a home folder", /(\/Users|\/home|\\Users)[/\\]\w+/],
  ["a loopback port of the stand-ins", /127\.0\.0\.1:\d+/],
  ["the agent's account", /\bClaude (Max|Pro|Team|Enterprise)\b/],
];

/** What `text` gives away: the patterns above, and `secrets` as whole words. */
export function leaks(text: string, secrets: string[]): string[] {
  const joined = text.replaceAll("\n", ""); // a terminal breaks a long word over two lines
  const found = PATTERNS.filter(([, p]) => p.test(text) || p.test(joined)).map(([name]) => name);
  const words = secrets.filter((secret) => {
    const word = new RegExp(`(?<!\\w)${RegExp.escape(secret)}(?!\\w)`, "i");
    return secret && word.test(text);
  });
  return [...found, ...words.map((secret) => `"${secret.slice(0, 2)}…"`)];
}
