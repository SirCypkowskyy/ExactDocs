import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Plug } from "lucide-react";
import { useState } from "react";
import { normalizeKey } from "@/shared/lib/credentials";
import { refreshGitHubApps } from "@/shared/lib/github-app/queries";
import { useLanguage } from "@/shared/lib/i18n";
import { Button } from "@/shared/ui/button";
import { CredentialField } from "@/shared/ui/credential-field";
import { Field } from "@/shared/ui/field";
import { FormAlert } from "@/shared/ui/form-alert";
import { connectApp } from "../api/github-app";
import { APP_INPUTS, EMPTY_APP } from "../constants";
import { useConnected } from "../hooks/use-setup-return";
import { messages } from "../messages";
import { explainApp, validateApp } from "../model/app";
import { FieldsForm } from "./fields-form";

/** Connect an app that exists: its client ID and its key, tried on GitHub before it is stored. */
export function ExistingForm({
  label,
  baseUrl,
  onConnected,
}: {
  label: string;
  /** The GitHub it is registered on, when it is known; else it is asked for. */
  baseUrl?: string;
  onConnected: () => void;
}) {
  const language = useLanguage();
  const t = messages[language];
  const [draft, setDraft] = useState(EMPTY_APP);
  const [tried, setTried] = useState(false);
  const errors = tried ? validateApp(draft, language) : {};
  const queryClient = useQueryClient();
  const connected = useConnected();
  const connect = useMutation({
    mutationFn: () =>
      connectApp({
        client_id: draft.clientId.trim(),
        private_key: normalizeKey(draft.key),
        base_url: baseUrl ?? draft.address.trim(),
      }),
    onSuccess: (apps) => {
      // The server holds the key now (stored encrypted): let go of the typed copy.
      setDraft(EMPTY_APP);
      setTried(false);
      connected(apps);
      onConnected();
    },
    onSettled: () => refreshGitHubApps(queryClient),
  });

  function submit() {
    if (connect.isPending) return;
    setTried(true);
    const found = validateApp(draft, language);
    const first = APP_INPUTS.find(([box]) => found[box]);
    if (first) document.getElementById(first[1])?.focus();
    else connect.mutate();
  }

  return (
    <FieldsForm label={label} onSubmit={submit}>
      <FormAlert
        id="existing-alert"
        message={connect.isError ? explainApp(connect.error, language) : undefined}
        cause={connect.error}
      />
      <Field
        id="app-client-id"
        label={t.existing.clientId}
        autoComplete="off"
        autoCapitalize="off"
        spellCheck={false}
        className="font-mono"
        value={draft.clientId}
        hint={t.existing.clientIdHint}
        error={errors.clientId}
        onChange={(e) => setDraft({ ...draft, clientId: e.target.value })}
      />
      <CredentialField
        id="app-key"
        kind="ssh_key"
        label={t.existing.key}
        hint={t.existing.keyHint}
        draft={{ secret: draft.key, username: "" }}
        error={errors.key}
        onChange={({ secret }) => setDraft((now) => ({ ...now, key: secret }))}
      />
      {!baseUrl && (
        <Field
          id="app-address"
          label={t.address}
          type="url"
          inputMode="url"
          autoComplete="off"
          spellCheck={false}
          value={draft.address}
          hint={t.addressHint}
          error={errors.address}
          onChange={(e) => setDraft({ ...draft, address: e.target.value })}
        />
      )}
      <Button variant="outline" className="self-start" pending={connect.isPending} onClick={submit}>
        <Plug aria-hidden="true" />
        {t.existing.submit}
      </Button>
    </FieldsForm>
  );
}
