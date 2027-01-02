import type { Credential, CredentialDraft } from "@/shared/lib/credentials";

export const EMPTY_CREDENTIAL: CredentialDraft = { secret: "", username: "" };

/** The instance's GitHub App as the credential: one object, so a list asked with it is asked once. */
export const GITHUB_APP: Credential = { kind: "github_app" };

export const MAX_TOKEN = 4096;

export const MAX_PRIVATE_KEY = 16 * 1024;

export const CREDENTIAL_USERNAME = /^[A-Za-z0-9._-]{1,100}$/;

export const LOOPBACK = /^http:\/\/(localhost|127\.0\.0\.1|\[::1\])(:\d+)?\//i;

export const PRIVATE_KEY_BLOCK =
  /^-----BEGIN ([A-Z0-9 ]*PRIVATE KEY)-----([\s\S]*?)-----END \1-----$/;

export const OPENSSH_MAGIC = "openssh-key-v1\0";

export const SERVER_PREFIX = /^not a usable credential:\s*/i;
