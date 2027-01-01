import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, X } from "lucide-react";
import { type FormEvent, type ReactNode, useCallback, useRef, useState } from "react";
import { toast } from "sonner";
import { EMPTY_CREDENTIAL, GITHUB_APP } from "@/shared/config/credentials";
import {
  type Credential,
  type CredentialDraft,
  credentialKindFor,
  credentialOf,
  type SecretKind,
  validateCredential,
} from "@/shared/lib/credentials";
import { refreshGitHubApps } from "@/shared/lib/github-app/queries";
import { common, useLanguage, useMessages } from "@/shared/lib/i18n";
import { type RefChoice, refToSend } from "@/shared/lib/refs";
import { useFocusAfterRender } from "@/shared/lib/use-focus-after-render";
import { Button } from "@/shared/ui/button";
import { CredentialField } from "@/shared/ui/credential-field";
import { FormAlert } from "@/shared/ui/form-alert";
import { GitHubAppInstallLink } from "@/shared/ui/github-app/install-link";
import { RefPicker } from "@/shared/ui/ref-picker";
import { accessQueryOptions, addVersion, refreshLibraries } from "../../api/settings";
import { versionsMessages } from "../../messages/versions";
import { explainAddVersion } from "../../model/explain";
import type { AddedVersion, Problem } from "../../model/settings";
import { AccessGate } from "../access/access-gate";
import type { Props } from "./props";

/** A refusal's words, with the way out when the answer is on GitHub or elsewhere on this page. */
function fieldMessage(p: Problem, library: string): ReactNode {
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
function AppRefusal({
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
      {fieldMessage(problem, library)}{" "}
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

/** The field a ref error belongs to: the typed ref when it is shown, else the picker. */
const refField = () => document.getElementById("ref-typed") ?? document.getElementById("ref");

const credentialField = () => document.getElementById("version-credential");
/** A replacement that does not even list the refs would not import either: say so now. */
const listProblem = (p: Problem, library: string) =>
  p.field === "credential" || p.install ? fieldMessage(p, library) : undefined;

/** What was refused, and where the form says so. */
function useRefusals(
  library: string,
  kind: SecretKind | undefined,
  { byApp, isPrivate }: { byApp: boolean; isPrivate: boolean | undefined },
) {
  const focusAfterRender = useFocusAfterRender();
  const [fieldError, setFieldError] = useState<ReactNode>();
  const [credentialError, setCredentialError] = useState<Problem>();
  const [problem, setProblem] = useState<Problem>();
  const [askCredential, setAskCredential] = useState(false);
  const showCredential = Boolean(kind && ((isPrivate && !byApp) || askCredential));
  // A library stays with the app, also once that was refused, until someone asks for the box.
  const withApp = byApp && !showCredential;

  function takeSecret() {
    setAskCredential(true);
    setCredentialError(undefined);
    focusAfterRender(credentialField);
  }

  function refuse(p: Problem) {
    if (!p.field) {
      setProblem(p);
      return;
    }
    setProblem(undefined);
    const secret = p.field === "credential";
    setFieldError(secret ? undefined : fieldMessage(p, library));
    setCredentialError(secret ? p : undefined);
    setAskCredential((was) => was || (secret && !withApp));
    // In the commit that shows the error, never a frame later.
    focusAfterRender(secret && !withApp ? credentialField : refField);
  }

  return {
    showCredential,
    withApp,
    problem,
    setProblem,
    fieldError,
    setFieldError,
    credentialError,
    setCredentialError,
    takeSecret,
    refuse,
  };
}

/** The box for a token or key that replaces what the library is read with. */
function ReplacementField({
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

export function AddVersionForm({
  owner,
  repo,
  library,
  Import,
  operator,
  onClose,
  onStart,
}: Props & { onClose: () => void }) {
  const language = useLanguage();
  const t = versionsMessages[language];
  const { cancel, close } = common[language];
  const queryClient = useQueryClient();
  const focusAfterRender = useFocusAfterRender();
  // Known before the picker asks anything: a private repository's refs need a credential.
  const access = useQuery(accessQueryOptions(owner, repo));
  const isPrivate = access.data?.private;
  // Read with the GitHub App: there is no token to give, and an instance admin lists with the app.
  const byApp = access.data?.credential === "github_app";
  // No version is preselected: adding one is a decision, not a default.
  const [choice, setChoice] = useState<RefChoice>({ kind: "none" });
  const [typed, setTyped] = useState("");
  const [added, setAdded] = useState<AddedVersion>();
  const [pending, setPending] = useState(false);
  // A replacement token or key: component state only (no mutation, query key or cache holds it).
  const [draft, setDraft] = useState<CredentialDraft>(EMPTY_CREDENTIAL);
  // What the ref list was asked with: set when focus leaves the box, not on every keystroke.
  const [listedWith, setListedWith] = useState<Credential>();
  const busy = useRef(false);

  const ref = refToSend(choice, typed);
  const kind = credentialKindFor(library.source_url);
  const {
    showCredential,
    withApp,
    problem,
    setProblem,
    fieldError,
    setFieldError,
    credentialError,
    setCredentialError,
    takeSecret,
    refuse,
  } = useRefusals(`/${owner}/${repo}`, kind, { byApp, isPrivate });

  function typedCredential(): { credential?: Credential; error?: string } {
    if (!kind || !showCredential || !draft.secret.trim()) return {};
    const error = validateCredential(kind, draft, language);
    if (error) return { error };
    const credential = credentialOf(kind, draft);
    return credential ? { credential } : {};
  }

  function commit() {
    const next = typedCredential();
    if (next.error) return;
    // Same secret, same object: the list is not asked for again.
    setListedWith((was) =>
      JSON.stringify(was) === JSON.stringify(next.credential) ? was : next.credential,
    );
  }

  /** What the app was refused for, while the library stays with it: no box for a token is open. */
  const appRefusal = (p: Problem) => (
    <AppRefusal problem={p} library={`/${owner}/${repo}`} kind={kind} onInstead={takeSecret} />
  );

  const unavailable = useCallback(() => setChoice({ kind: "other" }), []);
  const listRefused = (error: unknown) => {
    const p = explainAddVersion(error, "", kind, language);
    // The refusal of the import says the same already.
    if (credentialError?.message === p.message) return t.notListed;
    return withApp && p.field ? appRefusal(p) : listProblem(p, `/${owner}/${repo}`);
  };

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (busy.current) return;
    setProblem(undefined);
    if (!ref) {
      setFieldError(t.chooseRef);
      focusAfterRender(refField);
      return;
    }
    setFieldError(undefined);
    const sent = typedCredential();
    if (sent.error) {
      refuse({ field: "credential", message: sent.error });
      return;
    }
    setCredentialError(undefined);
    onStart();
    busy.current = true;
    setPending(true);
    try {
      const result = await addVersion(owner, repo, ref, sent.credential);
      // Stored encrypted on the server now: the form lets go of its copy.
      setDraft(EMPTY_CREDENTIAL);
      setListedWith(undefined);
      setAdded(result);
      // The app's page counts the libraries read with it, and this one may not be any more.
      if (sent.credential) void refreshGitHubApps(queryClient);
      toast.success(t.importingToast(ref), { description: t.importingDescription });
    } catch (error) {
      refuse(explainAddVersion(error, ref, sent.credential?.kind, language));
    } finally {
      busy.current = false;
      setPending(false);
      // A 409 means the library changed under us: reload what the page shows either way.
      refreshLibraries(queryClient);
    }
  }

  if (added) {
    return (
      <Import
        added={added}
        finish={
          <Button type="button" onClick={onClose}>
            <X aria-hidden="true" data-icon-motion="turn" />
            {close}
          </Button>
        }
      />
    );
  }

  return (
    <form onSubmit={submit} noValidate>
      <h3 className="text-section font-semibold">{t.add}</h3>
      <div className="mt-4">
        <FormAlert
          id="add-version-alert"
          {...problem}
          installFor={problem?.install ? `/${owner}/${repo}` : undefined}
        />
      </div>
      <div className="flex flex-col gap-5">
        {showCredential && kind && (
          <div className="fade-in">
            <ReplacementField
              library={`/${owner}/${repo}`}
              kind={kind}
              draft={draft}
              problem={credentialError}
              stored={isPrivate && !byApp}
              onChange={(d) => {
                setDraft(d);
                setCredentialError(undefined);
              }}
              onCommit={commit}
            />
          </div>
        )}
        <AccessGate access={access}>
          <RefPicker
            url={library.source_url}
            credential={listedWith ?? (byApp && operator ? GITHUB_APP : undefined)}
            library={listedWith ? undefined : library.id}
            explainRefusal={listRefused}
            unlisted={isPrivate ? (byApp ? t.unlistedApp : t.unlisted) : undefined}
            choice={choice}
            typed={typed}
            error={fieldError ?? (withApp && credentialError && appRefusal(credentialError))}
            explicit
            exclude={library.versions.map((v) => v.ref)}
            onChoice={(c) => {
              setChoice(c);
              setFieldError(undefined);
              if (c.kind === "other") {
                focusAfterRender(() => document.getElementById("ref-typed"));
              }
            }}
            onUnavailable={unavailable}
            onTyped={(v) => {
              setTyped(v);
              setFieldError(undefined);
            }}
          />
        </AccessGate>
        <p className="text-body text-muted-foreground">{t.sameRules}</p>
        <div className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
          <Button type="button" variant="ghost" onClick={onClose}>
            {cancel}
          </Button>
          <Button type="submit" pending={pending} className="min-w-32">
            <Plus aria-hidden="true" data-icon-motion="turn" />
            {t.addVersion}
          </Button>
        </div>
      </div>
    </form>
  );
}
