import { Link } from "@tanstack/react-router";
import { ChevronDown, KeyRound } from "lucide-react";
import { useMessages } from "@/shared/lib/i18n";
import { cn } from "@/shared/lib/utils";
import { Button, buttonVariants } from "@/shared/ui/button";
import { StateBadge } from "@/shared/ui/data-table/cells";
import { Popover, PopoverContent, PopoverTrigger } from "@/shared/ui/popover";
import { noAccessMessages } from "../../messages/no-access";

/** Synced once, but nothing reads the repository any more: the badge says why and where to fix it. */
export function NoAccess({ library }: { library: string }) {
  const t = useMessages(noAccessMessages);
  const [, owner = "", repo = ""] = library.split("/");
  return (
    <Popover>
      <PopoverTrigger asChild>
        <Button
          variant="ghost"
          size="sm"
          className="-mx-2 h-auto min-h-11 gap-x-1.5 px-2 py-1 data-[state=open]:bg-accent fine:min-h-8"
        >
          <StateBadge state="no_access" label={t.label} />
          <ChevronDown
            aria-hidden="true"
            className="text-muted-foreground transition-transform duration-(--dur-fast) ease-(--ease-out) in-data-[state=open]:rotate-180 motion-reduce:transition-none"
          />
        </Button>
      </PopoverTrigger>
      <PopoverContent
        align="start"
        className="w-96 max-w-[calc(100vw-2rem)] text-body"
        aria-label={t.whyOf(library)}
      >
        <p>{t.body}</p>
        <Link
          to="/libraries/$owner/$repo/settings"
          params={{ owner, repo }}
          hash="access-heading"
          className={cn(buttonVariants({ variant: "outline", size: "sm" }), "mt-3")}
        >
          <KeyRound aria-hidden="true" />
          {t.settings}
        </Link>
      </PopoverContent>
    </Popover>
  );
}
