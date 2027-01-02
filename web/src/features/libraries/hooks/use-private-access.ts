import { useState } from "react";
import { EMPTY_CREDENTIAL, GITHUB_APP } from "@/shared/config/credentials";
import {
  type Credential,
  type CredentialDraft,
  credentialKindFor,
  credentialOf,
  validateCredential,
} from "@/shared/lib/credentials";
import { appReads, useGitHubApps } from "@/shared/lib/github-app/queries";
import { type Language, useLanguage, useMessages } from "@/shared/lib/i18n";
import { addMessages } from "../messages/add";
import type { CheckedRepository } from "../model/add-library";
import { useAppPlace } from "./use-app-place";

export interface Checked extends CheckedRepository {
  url: string;
  /** What the check passed with; every later request of this form sends it. */
  credential?: Credential | undefined;
}

/** How a private repository is read: with one of the instance's GitHub Apps, or a secret given here. */
export type AccessWay = "github_app" | "secret";

/** The token or key to send with a check of `url`, or why the boxes can't be sent. */
function secretToSend(
  url: string,
  draft: CredentialDraft,
  needsAddress: string,
  language: Language,
): { credential?: Credential; error?: string } {
  const kind = credentialKindFor(url);
  if (!kind) return { error: needsAddress };
  const error = validateCredential(kind, draft, language);
  if (error) return { error };
  const credential = credentialOf(kind, draft);
  return credential ? { credential } : {};
}

/** A second check can wrap the same secret in a new credential. */
function sameSecret(sent: Credential, current: Credential | undefined) {
  if (sent.kind === "token") return current?.kind === "token" && current.token === sent.token;
  return (
    sent.kind === "ssh_key" &&
    current?.kind === "ssh_key" &&
    current.private_key === sent.private_key
  );
}

/**
 * "This repository is private" and how it is read: a token or key, or the GitHub App, offered to
 * an `operator` for the addresses on GitHub. The app is chosen from the start once one is connected
 * there; before that it is theirs to choose, and GitHub is asked nothing. The secret lives in this
 * state only (and in what a check passed with): never a query, storage or a URL. `url`: the address
 * typed now; `opened`: the box is ticked from the start, by way of an app.
 */
export function usePrivateAccess(operator: boolean, opened: boolean, url: string) {
  const t = useMessages(addMessages).address;
  const language = useLanguage();
  const [checked, setChecked] = useState<Checked>();
  const gitHubs = useGitHubApps(operator);
  const [open, setOpen] = useState(opened);
  const [chosen, setChosen] = useState<AccessWay | undefined>(opened ? "github_app" : undefined);
  const [draft, setDraft] = useState<CredentialDraft>(EMPTY_CREDENTIAL);
  /** On github.com an app can be connected; another GitHub is known by the app it has. */
  const offersWays = (url: string) =>
    gitHubs !== undefined && appReads(["https://github.com/", ...gitHubs], url);
  const wayFor = (url: string): AccessWay =>
    offersWays(url) ? (chosen ?? (appReads(gitHubs, url) ? "github_app" : "secret")) : "secret";
  const placed = useAppPlace(url, open && wayFor(url) === "github_app");
  /** Whether the instance has any app on this repository's GitHub. */
  const hasApps = appReads(gitHubs, url);
  const needsApp =
    wayFor(url) === "github_app" && (!hasApps || (placed.place && !placed.place.app) === true);
  return {
    open,
    draft,
    checked,
    setChecked,
    /** Closing the box forgets what was typed in it. */
    setOpen: (next: boolean) => {
      setOpen(next);
      if (next) return;
      setDraft(EMPTY_CREDENTIAL);
      setChosen(undefined);
    },
    /** Whether this address can be read with an app: one the instance has, or one connected now. */
    offersWays,
    /** The app is chosen for this address, and one that can read it has to be connected first. */
    needsApp,
    hasApps,
    ...placed,
    wayFor,
    /** The app needs no secret: one typed before is forgotten. */
    choose: (way: AccessWay) => {
      setChosen(way);
      if (way === "github_app") setDraft(EMPTY_CREDENTIAL);
    },
    /** Whoever types a secret means it, also when the address changes to one the app reads. */
    setDraft: (next: CredentialDraft) => {
      setDraft(next);
      setChosen("secret");
    },
    /** The library holds it now (stored encrypted): let go of the typed copy. */
    forget: (sent: Credential) => {
      if (sent.kind === "github_app") return;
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
      setChosen(undefined);
    },
    toSend: (): { credential?: Credential; error?: string } => {
      if (!open) return {};
      if (needsApp) return { error: t.connectFirst };
      if (wayFor(url) === "github_app") return { credential: GITHUB_APP };
      return secretToSend(url, draft, t.credentialNeedsAddress, language);
    },
  };
}
