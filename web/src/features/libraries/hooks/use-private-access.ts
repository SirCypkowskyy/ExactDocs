import { useState } from "react";
import { EMPTY_CREDENTIAL } from "@/shared/config/credentials";
import {
  type Credential,
  type CredentialDraft,
  credentialKindFor,
  credentialOf,
  validateCredential,
} from "@/shared/lib/credentials";
import { type Language, useLanguage, useMessages } from "@/shared/lib/i18n";
import { addMessages } from "../messages/add";
import type { CheckedRepository } from "../model/add-library";

export interface Checked extends CheckedRepository {
  url: string;
  /** The token or key the check passed with; every later request of this form sends it. */
  credential?: Credential | undefined;
}

/** The credential to send with a check of `url`, or why the boxes can't be sent. */
function credentialToSend(
  open: boolean,
  url: string,
  draft: CredentialDraft,
  needsAddress: string,
  language: Language,
): { credential?: Credential; error?: string } {
  if (!open) return {};
  const kind = credentialKindFor(url);
  if (!kind) return { error: needsAddress };
  const error = validateCredential(kind, draft, language);
  if (error) return { error };
  const credential = credentialOf(kind, draft);
  return credential ? { credential } : {};
}

/** A second check can wrap the same secret in a new credential. */
function sameSecret(sent: Credential, current: Credential | undefined) {
  return sent.kind === "token"
    ? current?.kind === "token" && current.token === sent.token
    : current?.kind === "ssh_key" && current.private_key === sent.private_key;
}

/**
 * "This repository is private" and its token or key. The secret lives in this state only (and in
 * what a check passed with): never a query, storage or a URL.
 */
export function usePrivateAccess() {
  const t = useMessages(addMessages).address;
  const language = useLanguage();
  const [checked, setChecked] = useState<Checked>();
  const [open, setOpen] = useState(false);
  const [draft, setDraft] = useState<CredentialDraft>(EMPTY_CREDENTIAL);
  return {
    open,
    draft,
    checked,
    setChecked,
    /** Closing the box forgets what was typed in it. */
    setOpen: (next: boolean) => {
      setOpen(next);
      if (!next) setDraft(EMPTY_CREDENTIAL);
    },
    setDraft,
    /** The library holds it now (stored encrypted): let go of the typed copy. */
    forget: (sent: Credential) => {
      setDraft((current) =>
        sameSecret(sent, credentialOf(sent.kind, current)) ? EMPTY_CREDENTIAL : current,
      );
      setChecked((c) =>
        c && sameSecret(sent, c.credential) ? { ...c, credential: undefined } : c,
      );
    },
    reset: () => {
      setChecked(undefined);
      setOpen(false);
      setDraft(EMPTY_CREDENTIAL);
    },
    toSend: (url: string) => credentialToSend(open, url, draft, t.credentialNeedsAddress, language),
  };
}
