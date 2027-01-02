import { useMutation, useQueryClient } from "@tanstack/react-query";
import { ExternalLink } from "lucide-react";
import { useState } from "react";
import { refreshGitHubApps } from "@/shared/lib/github-app/queries";
import { useLanguage } from "@/shared/lib/i18n";
import { Button } from "@/shared/ui/button";
import { Field } from "@/shared/ui/field";
import { FormAlert } from "@/shared/ui/form-alert";
import { startSetup } from "../api/github-app";
import { GITHUB_DOT_COM } from "../constants";
import { messages } from "../messages";
import { explainApp, openOnGitHub, type SetupDraft, validateSetup } from "../model/app";
import { FieldsForm } from "./fields-form";

/** An account on GitHub; `organization`: null when GitHub did not say what it is. */
export interface AppAccount {
  name: string;
  organization: boolean | null;
}

/** Why the account's box holds what it holds. */
function ownerHint(t: (typeof messages)["en"]["create"], account: AppAccount | undefined) {
  if (!account) return t.accountHint;
  if (account.organization === null) return t.ownerUnknown(account.name);
  return account.organization ? t.ownerOrganization(account.name) : t.ownerPerson(account.name);
}

/** Create the app on GitHub, which asks for its name and sends the browser back. */
export function CreateForm({
  label,
  baseUrl,
  account,
  returnPath,
  onLeave,
}: {
  label: string;
  /** The GitHub to create it on, when it is known; else it is asked for. */
  baseUrl?: string | undefined;
  /** Whose repositories the app is for; without it, whoever the person says. */
  account?: AppAccount | undefined;
  /** The page of this instance GitHub sends the browser back to. */
  returnPath: string;
  /** Called right before the browser leaves for GitHub. */
  onLeave?: () => void;
}) {
  const language = useLanguage();
  const t = messages[language];
  const [typed, setTyped] = useState<Partial<SetupDraft>>({});
  const draft: SetupDraft = {
    account: account?.name ?? "",
    address: baseUrl ?? GITHUB_DOT_COM,
    ...typed,
  };
  const [tried, setTried] = useState(false);
  const errors = tried ? validateSetup(draft, language) : {};
  const queryClient = useQueryClient();
  const start = useMutation({
    mutationFn: () => {
      const name = draft.account.trim();
      const known = name === account?.name ? account.organization : null;
      return startSetup({
        return_url: new URL(returnPath, window.location.origin).href,
        base_url: draft.address.trim(),
        ...(name && { account: name }),
        ...(known !== null && { organization: known }),
      });
    },
    // Refused because an app is there by now: show it.
    onError: () => refreshGitHubApps(queryClient),
  });

  function submit() {
    if (start.isPending) return;
    setTried(true);
    const found = validateSetup(draft, language);
    if (found.account) document.getElementById("app-account")?.focus();
    else if (found.address) document.getElementById("setup-address")?.focus();
    else {
      start.mutate(undefined, {
        // Here, not in the mutation: whoever left this form meanwhile isn't taken to GitHub.
        onSuccess: (setup) => {
          onLeave?.();
          openOnGitHub(setup);
        },
      });
    }
  }

  return (
    <FieldsForm label={label} onSubmit={submit}>
      <FormAlert
        id="create-alert"
        message={start.isError ? explainApp(start.error, language) : undefined}
        cause={start.error}
      />
      <Field
        id="app-account"
        label={t.create.account}
        autoComplete="off"
        autoCapitalize="off"
        spellCheck={false}
        value={draft.account}
        hint={ownerHint(t.create, account)}
        error={errors.account}
        onChange={(e) => setTyped({ ...typed, account: e.target.value })}
      />
      {!baseUrl && (
        <Field
          id="setup-address"
          label={t.address}
          type="url"
          inputMode="url"
          autoComplete="off"
          spellCheck={false}
          value={draft.address}
          hint={t.addressHint}
          error={errors.address}
          onChange={(e) => setTyped({ ...typed, address: e.target.value })}
        />
      )}
      <p id="app-name-hint" className="text-small text-muted-foreground">
        {t.create.nameHint(draft.account.trim())}
      </p>
      <Button
        className="self-start"
        aria-describedby="app-name-hint"
        pending={start.isPending}
        onClick={submit}
      >
        <ExternalLink aria-hidden="true" data-icon-motion="out" />
        {t.create.submit}
      </Button>
    </FieldsForm>
  );
}
