import type { ReactNode } from "react";
import { modeBox } from "@/shared/config/ui";
import { useMessages } from "@/shared/lib/i18n";
import { cn } from "@/shared/lib/utils";
import { ProviderMark } from "@/shared/ui/brand-marks";
import { FieldError } from "@/shared/ui/states/field-error";
import type { AccessWay } from "../../hooks/use-private-access";
import { addMessages } from "../../messages/add";
import type { AppPlace } from "../../model/add-library";
import { AppSteps } from "./app-steps";

/** One way to read the repository: a card that is a radio button, named by its title. */
function Way({
  way,
  brand,
  title,
  hint,
  chosen,
  inputId,
  describedBy,
  onChoose,
}: {
  way: AccessWay;
  /** The mark beside the title; a key without one. */
  brand?: "github";
  title: string;
  hint: string;
  chosen: AccessWay;
  inputId?: string | undefined;
  describedBy?: string | undefined;
  onChoose: (way: AccessWay) => void;
}) {
  const id = `access-${way}`;
  const on = chosen === way;
  return (
    <label
      className={cn(
        "flex min-w-0 cursor-pointer items-start gap-3 rounded-lg border p-4 transition-colors duration-(--dur-fast) has-focus-visible:ring-2 has-focus-visible:ring-ring",
        on ? "border-primary bg-secondary/60" : "border-border hover:bg-secondary/40",
      )}
    >
      <input
        id={inputId}
        type="radio"
        name="access-way"
        value={way}
        checked={on}
        aria-labelledby={`${id}-title`}
        aria-describedby={cn(`${id}-hint`, describedBy)}
        onChange={() => onChoose(way)}
        className={cn(modeBox, "cursor-pointer outline-none")}
      />
      <span className="min-w-0">
        <span className="flex items-center gap-2 text-body font-medium">
          <ProviderMark icon={brand} />
          <span id={`${id}-title`}>{title}</span>
        </span>
        <span id={`${id}-hint`} className="mt-1 block text-small text-muted-foreground">
          {hint}
        </span>
      </span>
    </label>
  );
}

/**
 * The choice an instance admin has for a repository on GitHub: a GitHub App, with nothing
 * to paste, or an access token. Without an app of the repository's owner, choosing it shows how to
 * connect one (`connect`). A refusal of the app is said here.
 */
export function AccessWays({
  url,
  way,
  read,
  error,
  install,
  place,
  asking,
  another,
  connect,
  onChoose,
}: {
  url: string;
  way: AccessWay;
  /** The app has read this repository. */
  read: boolean;
  error: string | undefined;
  install: boolean;
  /** Which app reads this repository, once GitHub said (`asking` until then). */
  place: AppPlace | undefined;
  asking: boolean;
  /** The instance has apps, though maybe none for this repository's owner. */
  another: boolean;
  /** Connects an app right here; undefined when one is there to read the repository. */
  connect: ReactNode;
  onChoose: (way: AccessWay) => void;
}) {
  const t = useMessages(addMessages).address;
  const app = way === "github_app";
  return (
    <div className="flex flex-col gap-3">
      <fieldset className="min-w-0">
        <legend className="text-body font-medium">{t.way}</legend>
        <div className="mt-2 grid gap-3 sm:grid-cols-2">
          <Way
            way="github_app"
            brand="github"
            title={t.githubApp}
            hint={t.githubAppHint}
            chosen={way}
            // Where a refusal of the credential puts the focus: here, or in the token's box.
            inputId={app ? "credential" : undefined}
            describedBy={app && error ? "credential-error" : undefined}
            onChoose={onChoose}
          />
          <Way
            way="secret"
            title={t.accessToken}
            hint={t.accessTokenHint}
            chosen={way}
            onChoose={onChoose}
          />
        </div>
      </fieldset>
      {app && error && <FieldError id="credential-error">{error}</FieldError>}
      {app && (
        <AppSteps
          url={url}
          read={read}
          install={install && Boolean(error)}
          place={place}
          asking={asking}
          another={another}
          connect={connect}
        />
      )}
    </div>
  );
}
