import { ExternalLink, Trash2 } from "lucide-react";
import type { ReactNode } from "react";
import { useMessages } from "@/shared/lib/i18n";
import { cn } from "@/shared/lib/utils";
import { Button, buttonVariants } from "../button";
import { messages } from "../messages";

/** What confirms a dialog: its submit button, or a link to the other site where it is done. */
export function ConfirmAction({
  href,
  label,
  tone,
  icon,
  armed,
  pending,
  onOpen,
}: {
  href: string | undefined;
  label: string;
  tone: "destructive" | "default";
  icon: ReactNode;
  /** False until a typed confirmation matches. */
  armed: boolean;
  pending: boolean;
  /** The link was opened. */
  onOpen: () => void;
}) {
  const t = useMessages(messages).githubApp;
  if (href) {
    return (
      <a
        href={href}
        target="_blank"
        rel="noopener noreferrer"
        onClick={onOpen}
        className={cn(buttonVariants({ variant: "default" }), "min-w-32")}
      >
        {label}
        <ExternalLink aria-hidden="true" data-icon-motion="out" />
        <span className="sr-only">{t.newTab}</span>
      </a>
    );
  }
  return (
    <Button
      type="submit"
      variant={tone === "destructive" ? "destructive-solid" : "default"}
      pending={pending}
      aria-disabled={!armed || pending || undefined}
      className={cn(
        "min-w-32",
        // Not armed yet (typed confirmation): a neutral, readable button that is clearly
        // not ready. The colour arrives with the matching text.
        !armed &&
          "aria-disabled:cursor-not-allowed aria-disabled:bg-secondary aria-disabled:text-muted-foreground aria-disabled:ring-1 aria-disabled:ring-border aria-disabled:ring-inset aria-disabled:hover:bg-secondary",
      )}
    >
      {icon === undefined && tone === "destructive" ? (
        <Trash2 aria-hidden="true" data-icon-motion="warn" />
      ) : (
        icon
      )}
      {label}
    </Button>
  );
}
