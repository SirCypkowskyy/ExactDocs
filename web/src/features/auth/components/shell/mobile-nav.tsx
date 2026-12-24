import { Link } from "@tanstack/react-router";
import { KeyRound, LogOut, Menu } from "lucide-react";
import { useState } from "react";
import { useMessages } from "@/shared/lib/i18n";
import { cn } from "@/shared/lib/utils";
import {
  Accordion,
  AccordionContent,
  AccordionItem,
  AccordionTrigger,
} from "@/shared/ui/accordion";
import { bandIconButton } from "@/shared/ui/interface-controls";
import { Sheet, SheetContent, SheetDescription, SheetTitle, SheetTrigger } from "@/shared/ui/sheet";
import { Tooltip } from "@/shared/ui/tooltip";
import { Wordmark } from "@/shared/ui/wordmark";
import { useSession } from "../../hooks/use-session";
import { messages } from "../../messages";
import { EntryRow } from "./entry-row";
import { type Entry, type Group, useCurrent } from "./places";
import { SignOutFailed, useShellSignOut } from "./sign-out";

/** The phone's navigation: a sheet from the left, the daily places first, the panels as an accordion. */
export function MobileNav({ entries, groups }: { entries: Entry[]; groups: Group[] }) {
  const [open, setOpen] = useState(false);
  const t = useMessages(messages);
  const current = useCurrent();
  const session = useSession();
  const { pending, failed, run } = useShellSignOut();
  const accessSignOut = session?.source === "cloudflare_access" ? session.sign_out_url : null;
  const row =
    "flex min-h-11 items-start gap-3 rounded-md px-3 py-2.5 text-body outline-none transition-[color,background-color,scale] duration-(--dur-fast) ease-(--ease-out) motion-safe:active:scale-[0.99] focus-visible:ring-2 focus-visible:ring-ring aria-[current=page]:bg-route-soft can-hover:hover:bg-accent";
  const close = () => setOpen(false);
  return (
    <Sheet open={open} onOpenChange={setOpen}>
      <Tooltip label={t.nav.menu}>
        <SheetTrigger aria-label={t.nav.menu} className={cn(bandIconButton, "-ml-1.5 md:hidden")}>
          <Menu aria-hidden="true" className="size-5!" />
        </SheetTrigger>
      </Tooltip>
      <SheetContent side="left" className="w-[min(22rem,88vw)] gap-0 p-0">
        <div className="flex h-14 items-center px-4">
          <SheetTitle className="sr-only">ExactDocs</SheetTitle>
          <Wordmark className="h-7" />
          <SheetDescription className="sr-only">{t.nav.sheetDescription}</SheetDescription>
        </div>
        <nav aria-label={t.nav.main} className="flex flex-col gap-0.5 overflow-y-auto px-2 pb-2">
          {entries.map((entry) => (
            <Link
              key={entry.to}
              to={entry.to}
              onClick={close}
              className={row}
              {...(current(entry.to) && { "aria-current": "page" as const })}
            >
              <EntryRow entry={entry} />
            </Link>
          ))}
          <Accordion
            type="multiple"
            defaultValue={groups.filter((g) => g.items.some((e) => current(e.to))).map((g) => g.id)}
            className="mt-1"
          >
            {groups.map((group) => (
              <AccordionItem key={group.id} value={group.id}>
                <AccordionTrigger>
                  {/* Wrapped: the trigger turns its own direct svg (the chevron) when open. */}
                  <span className="flex items-center gap-3">
                    <group.icon aria-hidden="true" className="size-[1.125rem] flex-none" />
                    {group.label}
                  </span>
                </AccordionTrigger>
                <AccordionContent className="grid gap-0.5">
                  {group.items.map((entry) => (
                    <Link
                      key={entry.to}
                      to={entry.to}
                      onClick={close}
                      className={row}
                      {...(current(entry.to) && { "aria-current": "page" as const })}
                    >
                      <EntryRow entry={entry} />
                    </Link>
                  ))}
                </AccordionContent>
              </AccordionItem>
            ))}
          </Accordion>
        </nav>
        <div className="mt-auto grid gap-0.5 border-t border-border px-2 py-2">
          <Link
            to="/account"
            onClick={close}
            className={row}
            activeProps={{ "aria-current": "page" }}
          >
            <KeyRound aria-hidden="true" data-icon-motion="tilt" className="mt-0.5 size-4" />
            {t.account.accountAndTokens}
          </Link>
          {accessSignOut ? (
            <a href={accessSignOut} className={row}>
              <LogOut aria-hidden="true" data-icon-motion="forward" className="mt-0.5 size-4" />
              {t.signOut.action}
            </a>
          ) : (
            <button
              type="button"
              className={cn(row, "w-full cursor-pointer")}
              aria-busy={pending}
              onClick={() => void run()}
            >
              <LogOut aria-hidden="true" data-icon-motion="forward" className="mt-0.5 size-4" />
              {t.signOut.action}
            </button>
          )}
          <SignOutFailed failed={failed} />
        </div>
      </SheetContent>
    </Sheet>
  );
}
