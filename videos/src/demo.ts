// The demo data that is drawn, not recorded: github.com/SirCypkowskyy/acme-payments, whose commits
// never change, and Acme Store of the recordings (e2e/screenshots.py). ../README.md has more.
export const PAYMENTS = "/sircypkowskyy/acme-payments";
export const REPOSITORY = "SirCypkowskyy/acme-payments";

/** The refs of the repository and their commits, the newest first. */
export const REFS = [
  { ref: "next", commit: "fb36122" },
  { ref: "v1.4.0", commit: "fc5c414" },
  { ref: "v1.3.0", commit: "b5b93d8" },
];
/** What the server of the recordings has imported. */
export const LIBRARIES = [
  { library: PAYMENTS, ref: "v1.4.0", commit: "fc5c414" },
  { library: PAYMENTS, ref: "v1.3.0", commit: "b5b93d8" },
  { library: "/acme/store", ref: "v2.1.0", commit: "7bd0779" },
];
/** Some of the files of v1.4.0. */
export const FILES = ["docs/guide/install.md", "docs/guide/auth.md", "docs/reference/errors.md"];
