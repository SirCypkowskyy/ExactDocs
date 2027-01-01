import type { CredentialDraft, SecretKind } from "@/shared/lib/credentials";
import { useMessages } from "@/shared/lib/i18n";
import { CredentialField } from "@/shared/ui/credential-field";
import { GitHubAppInstallLink } from "@/shared/ui/github-app/install-link";
import { versionsMessages } from "../../messages/versions";
import type { Problem } from "../../model/settings";

/** A refusal's words, with the way out when the answer is on GitHub or elsewhere on this page. */
export function FieldMessage({ problem: p, library }: { problem: Problem; library: string }) {
  if (p.install) {
    return (
      <>
        {p.message} <GitHubAppInstallLink library={library} />
      </>
    );
  }
  if (!p.jump) return p.message;
  return (
    <>
      {p.message}{" "}
      <a href={p.jump.href} className="underline underline-offset-2">
        {p.jump.label}
      </a>
      .
    </>
  );
}

/** What an app was refused for, and the way on without it: a token or key, once `onInstead`. */
export function AppRefusal({
  problem,
  library,
  kind,
  onInstead,
}: {
  problem: Problem;
  library: string;
  /** What its address takes; undefined: neither. */
  kind: SecretKind | undefined;
  onInstead: () => void;
}) {
  const t = useMessages(versionsMessages);
  return (
    <>
      <FieldMessage problem={problem} library={library} />{" "}
      {kind && (
        <button
          type="button"
          onClick={onInstead}
          className="rounded underline underline-offset-2 outline-none focus-visible:ring-2 focus-visible:ring-ring"
        >
          {t.instead[kind]}
        </button>
      )}
    </>
  );
}

/** The box for a token or key that replaces what the library is read with. */
export function ReplacementField({
  library,
  kind,
  problem,
  stored,
  ...field
}: {
  library: string;
  kind: SecretKind;
  draft: CredentialDraft;
  problem: Problem | undefined;
  /** A token or key is stored already, so this one may stay empty. */
  stored: boolean | undefined;
  onChange: (draft: CredentialDraft) => void;
  onCommit: () => void;
}) {
  const t = useMessages(versionsMessages);
  return (
    <CredentialField
      id="version-credential"
      kind={kind}
      error={problem?.message}
      errorAction={problem?.install && <GitHubAppInstallLink library={library} />}
      hint={stored ? t.storedHint[kind === "token" ? "token" : "key"] : t.newHint}
      {...field}
    />
  );
}
