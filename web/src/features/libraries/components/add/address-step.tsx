import { Check } from "lucide-react";
import type { ReactNode } from "react";
import { type CredentialDraft, credentialKindFor } from "@/shared/lib/credentials";
import { useMessages } from "@/shared/lib/i18n";
import { CredentialField } from "@/shared/ui/credential-field";
import { Field } from "@/shared/ui/field";
import { FieldError } from "@/shared/ui/states/field-error";
import type { AccessWay, Checked, usePrivateAccess } from "../../hooks/use-private-access";
import { addMessages } from "../../messages/add";
import { TakenLinks } from "../add-library-link";
import { AccessWays } from "./access-ways";

function RepoFound({ checked }: { checked: Checked | undefined }) {
  const t = useMessages(addMessages).address;
  const hosts: Readonly<Record<string, string>> = t.hosts;
  return (
    <>
      <p role="status" className="min-h-5 text-body text-muted-foreground">
        {checked && (
          <span className="fade-in inline-flex items-start gap-1.5">
            <Check
              aria-hidden="true"
              data-icon-motion="draw"
              className="mt-0.5 size-4 shrink-0 text-route"
            />
            <span className="min-w-0 [overflow-wrap:anywhere]">
              {t.foundOn(hosts[checked.host] ?? t.hosts.git)}{" "}
              {checked.default_branch ? t.defaultBranch(checked.default_branch) : t.noDefaultBranch}
            </span>
          </span>
        )}
      </p>
      {checked?.host_key_fingerprint && <HostKey fingerprint={checked.host_key_fingerprint} />}
    </>
  );
}

/** An SSH server's key, to compare with the one the host publishes before anything is added. */
function HostKey({ fingerprint }: { fingerprint: string }) {
  const t = useMessages(addMessages).address;
  return (
    <div className="fade-in rounded-md border border-border bg-secondary/60 px-3 py-2.5 text-body">
      <p className="font-medium">{t.hostKeyTitle}</p>
      <code className="mt-1 block font-mono text-small break-all text-foreground select-all">
        {fingerprint}
      </code>
      <p className="mt-1 text-muted-foreground">{t.hostKeyHint}</p>
    </div>
  );
}

/** The secret's box; without an address that says which one, what such an address looks like. */
function SecretAccess({
  url,
  draft,
  error,
  onChange,
}: {
  url: string;
  draft: CredentialDraft;
  error: string | undefined;
  onChange: (draft: CredentialDraft) => void;
}) {
  const t = useMessages(addMessages).address;
  const kind = credentialKindFor(url);
  if (kind) {
    return (
      <div className="fade-in">
        <CredentialField
          id="credential"
          kind={kind}
          draft={draft}
          error={error}
          onChange={onChange}
        />
      </div>
    );
  }
  return (
    <div id="credential" tabIndex={-1} className="fade-in text-body outline-none">
      {error ? (
        <FieldError id="credential-error">{error}</FieldError>
      ) : (
        <p className="text-muted-foreground">{t.privateNeedsAddress}</p>
      )}
    </div>
  );
}

/** Opt in to a private repository: the GitHub App where it applies, else a token or deploy key. */
function PrivateAccess({
  access,
  url,
  error,
  install,
  connect,
  onOpen,
  onChoose,
  onChange,
}: {
  access: ReturnType<typeof usePrivateAccess>;
  url: string;
  error: string | undefined;
  install: boolean;
  connect: ReactNode;
  onOpen: (open: boolean) => void;
  onChoose: (way: AccessWay) => void;
  onChange: (draft: CredentialDraft) => void;
}) {
  const t = useMessages(addMessages).address;
  const way = access.wayFor(url);
  return (
    <div className="flex flex-col gap-3">
      <label className="inline-flex min-h-11 cursor-pointer items-center gap-2.5 self-start text-body font-medium md:min-h-8">
        <input
          id="private"
          type="checkbox"
          checked={access.open}
          onChange={(e) => onOpen(e.target.checked)}
          className="size-4 cursor-pointer accent-primary"
        />
        {t.private}
      </label>
      {access.open && access.offersWays(url) && (
        <div className="fade-in">
          <AccessWays
            url={url}
            way={way}
            read={access.checked?.credential?.kind === "github_app"}
            error={error}
            install={install}
            place={access.place}
            asking={access.asking}
            another={access.hasApps}
            connect={access.needsApp ? (connect ?? null) : undefined}
            onChoose={onChoose}
          />
        </div>
      )}
      {access.open && way === "secret" && (
        <SecretAccess url={url} draft={access.draft} error={error} onChange={onChange} />
      )}
    </div>
  );
}

/** The address, and how to get into it when it is private; then what the check found. */
export function AddressStep({
  url,
  error,
  taken,
  alertId,
  access,
  accessError,
  install,
  connect,
  picker,
  checked,
  onEdit,
  onAccessChanged,
}: {
  url: string;
  error: string | undefined;
  /** The library that holds the ID this address proposes (`/owner/repo`): the error links to it. */
  taken: string | undefined;
  alertId: string | undefined;
  access: ReturnType<typeof usePrivateAccess>;
  accessError: string | undefined;
  /** `accessError` is fixed by installing the GitHub App on the repository. */
  install: boolean;
  /** Connects a GitHub App in this form, for when none can read the repository. */
  connect: ReactNode;
  /** Another way to fill the address in. */
  picker: ReactNode;
  checked: Checked | undefined;
  onEdit: (url: string) => void;
  /** `restart`: what was checked no longer holds, so the form goes back to the check. */
  onAccessChanged: (restart: boolean) => void;
}) {
  const t = useMessages(addMessages).address;
  return (
    <div className="flex flex-col gap-3">
      <Field
        id="url"
        label={t.label}
        type="url"
        inputMode="url"
        autoComplete="off"
        spellCheck={false}
        placeholder="https://github.com/SirCypkowskyy/acme-payments"
        value={url}
        error={error}
        errorAction={taken ? <TakenLinks id={taken} /> : undefined}
        alertId={alertId}
        hint={error ? undefined : t.hint}
        onChange={(e) => onEdit(e.target.value)}
      />
      {picker}
      <PrivateAccess
        access={access}
        url={url}
        error={accessError}
        install={install}
        connect={connect}
        onOpen={(open) => {
          access.setOpen(open);
          onAccessChanged(Boolean(checked && (open || checked.credential)));
        }}
        onChoose={(way) => {
          access.choose(way);
          onAccessChanged(Boolean(checked));
        }}
        onChange={(draft) => {
          access.setDraft(draft);
          onAccessChanged(Boolean(checked));
        }}
      />
      <RepoFound checked={checked} />
    </div>
  );
}
