// The demo data that is drawn, not recorded: github.com/SirCypkowskyy/acme-payments, whose commits
// never change, and Acme Store of the recordings (e2e/screenshots.py). ../README.md has more.
export const PAYMENTS = "/sircypkowskyy/acme-payments";
export const REPOSITORY = "SirCypkowskyy/acme-payments";

/** The refs of the repository and their commits, the newest first. */
export const REFS = [
  { ref: "next", commit: "ddf57d9" },
  { ref: "v1.4.0", commit: "4d22cd3" },
  { ref: "v1.3.0", commit: "4c950dc" },
];
/** What the server of the recordings has imported. */
export const LIBRARIES = [
  { library: PAYMENTS, ref: "v1.4.0", commit: "4d22cd3" },
  { library: PAYMENTS, ref: "v1.3.0", commit: "4c950dc" },
  { library: "/acme/store", ref: "v2.1.0", commit: "7bd0779" },
];
/** Some of the files of v1.4.0. */
export const FILES = ["docs/guide/install.md", "docs/guide/auth.md", "docs/reference/errors.md"];
/** The folders of v1.4.0 and their documents, without those that context7.json leaves out. */
export const FOLDERS = [
  { folder: "docs/api/", files: 2 },
  { folder: "docs/guide/", files: 5 },
  { folder: "docs/legacy/", files: 3 },
  { folder: "docs/reference/", files: 2 },
  { folder: "docs/*.md", files: 2 },
];
/** What the library's context7.json tells agents. */
export const RULES = ["Use v2 client", "Pass an idempotency key to every payments.create call"];
