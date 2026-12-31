import { useQuery } from "@tanstack/react-query";
import { ExternalLink } from "lucide-react";
import { installationPageQueryOptions } from "@/shared/lib/github-app/queries";
import { useMessages } from "@/shared/lib/i18n";
import { messages } from "../messages";

/** A link to an app's installation page, in a new tab: what was typed here is still here after. */
export function InstallLink({
  href,
  label,
  className = "rounded-sm whitespace-nowrap underline underline-offset-2 outline-none focus-visible:ring-2 focus-visible:ring-ring",
}: {
  href: string;
  /** Shorter words, where what is installed is plain. */
  label?: string;
  /** Looks other than a link in a sentence (a button's). */
  className?: string;
}) {
  const t = useMessages(messages).githubApp;
  return (
    <a href={href} target="_blank" rel="noopener noreferrer" className={className}>
      {label ?? t.install}
      <ExternalLink
        aria-hidden="true"
        data-icon-motion="out"
        className="ml-1 inline size-3.5 align-[-0.125em]"
      />
      <span className="sr-only"> {t.newTab}</span>
    </a>
  );
}

/**
 * The way out of "the app has no access": the installation page of the one a library is, or can
 * be, read with. GitHub is asked for the address only when this shows.
 */
export function GitHubAppInstallLink({
  library,
  wasSuspended = false,
}: {
  library: string;
  /** The app was refused because it was suspended: once it no longer is, there is no way to show. */
  wasSuspended?: boolean;
}) {
  const t = useMessages(messages).githubApp;
  const { data, isError } = useQuery(installationPageQueryOptions(library));
  if (isError) return <span>{t.noPage}</span>;
  if (!data) return null;
  if (data.url === null) {
    return <span className="text-destructive-ink">{data.why === "gone" ? t.gone : t.none}</span>;
  }
  if (wasSuspended && data.installed) return <span>{t.resumed}</span>;
  return <InstallLink href={data.url} label={data.suspended ? t.resume : t.install} />;
}
