import { useState } from "react";
import { useLanguage } from "@/shared/lib/i18n";
import { Button } from "@/shared/ui/button";
import { FormAlert } from "@/shared/ui/form-alert";
import { GITHUB_DOT_COM } from "../constants";
import type { SetupFinish } from "../hooks/use-setup-return";
import { messages } from "../messages";
import { explainReturn } from "../model/app";
import { type AppAccount, CreateForm } from "./create-form";
import { ExistingForm } from "./existing-form";

/**
 * Connect an app without leaving the form that needs one: GitHub creates it and
 * sends the browser back to `returnPath`, or the details of an existing app are given here.
 */
export function ConnectApp({
  returnPath,
  finish,
  account,
  baseUrl = GITHUB_DOT_COM,
  onLeave,
  onConnected,
}: {
  returnPath: string;
  /** The finishing of an app created a moment ago (`useSetupReturn`). */
  finish: SetupFinish;
  /** Whose repositories the app is for. */
  account?: AppAccount | undefined;
  /** The GitHub it is on. */
  baseUrl?: string | undefined;
  /** The browser is about to leave for GitHub: keep what was typed. */
  onLeave: () => void;
  /** An existing app was connected here; these boxes go away. */
  onConnected: () => void;
}) {
  const language = useLanguage();
  const t = messages[language];
  const [existing, setExisting] = useState(false);
  const words = existing ? t.existing : t.create;
  if (finish.isPending) {
    return (
      <p role="status" className="text-body text-muted-foreground">
        {t.page.finishing}
      </p>
    );
  }
  return (
    <div className="flex flex-col gap-4">
      <p className="max-w-[68ch] text-body text-muted-foreground">
        {existing ? t.inline.existing : t.inline.create}
      </p>
      {finish.isError && (
        <FormAlert
          id="return-alert"
          message={explainReturn(finish.error, language)}
          cause={finish.error}
        />
      )}
      {existing ? (
        <ExistingForm label={words.title} baseUrl={baseUrl} onConnected={onConnected} />
      ) : (
        <CreateForm
          label={words.title}
          baseUrl={baseUrl}
          account={account}
          returnPath={returnPath}
          onLeave={onLeave}
        />
      )}
      <Button
        variant="ghost"
        className="-ml-3 self-start"
        onClick={() => {
          finish.reset();
          setExisting(!existing);
        }}
      >
        {existing ? t.inline.toCreate : t.inline.toExisting}
      </Button>
    </div>
  );
}
