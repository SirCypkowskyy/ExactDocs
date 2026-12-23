import { Link } from "@tanstack/react-router";
import { Activity } from "lucide-react";
import { useMessages } from "@/shared/lib/i18n";
import { buttonVariants } from "@/shared/ui/button";
import { messages } from "../../messages";

/**
 * To the jobs of a library, or of one version: why there is nothing to read yet. Every reader may
 * open them, while adding a version needs a role the client does not know.
 */
export function JobsLink({ library, version }: { library: string; version?: string }) {
  const t = useMessages(messages).page;
  return (
    <Link
      to="/jobs"
      search={{ library, ...(version && { version }) }}
      className={buttonVariants({ variant: "outline", size: "sm" })}
    >
      <Activity aria-hidden="true" data-icon-motion="pop" />
      {t.seeJobs}
    </Link>
  );
}
