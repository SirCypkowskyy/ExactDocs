import { Link, useLocation } from "@tanstack/react-router";
import { Search } from "lucide-react";
import type { ReactNode } from "react";
import { useMessages } from "@/shared/lib/i18n";
import { cn } from "@/shared/lib/utils";
import { bandIconButton, InterfaceCluster } from "@/shared/ui/interface-controls";
import { Tooltip } from "@/shared/ui/tooltip";
import { Wordmark } from "@/shared/ui/wordmark";
import { usePreferencesSync } from "../hooks/use-preferences-sync";
import { useSession } from "../hooks/use-session";
import { messages } from "../messages";
import { DesktopNav } from "./shell/desktop-nav";
import { MobileNav } from "./shell/mobile-nav";
import { groups, primary } from "./shell/places";
import { UserMenu } from "./shell/user-menu";

/*
 * The app shell, after the free shadcnblocks navbars 1, 5 and 35 (a navigation menu whose panels
 * list icon links with one line each, a phone sheet with an accordion) and "Application Shell 3"
 * (the frame and the sheet). The band holds the sign, the two places people work in every day as
 * direct links, the rest in two panels, and the interface console; the page lives on the sheet.
 */

/** Header band and the sheet for signed-in pages. The auth pages bring their own frame. */
export function AppShell({
  children,
  search,
  banner,
}: {
  children: ReactNode;
  search?: ReactNode;
  /** Notices at the top of the sheet, above the page (the instance banner). */
  banner?: ReactNode;
}) {
  const session = useSession();
  usePreferencesSync(Boolean(session?.account));
  const t = useMessages(messages);
  const onSearch = useLocation({ select: (l) => l.pathname === "/search" });
  const isAdmin = session?.account?.role === "admin";
  const entries = primary(t.nav);
  const visible = groups(t.nav).filter((group) => !group.admin || isAdmin);

  return (
    <div className="flex flex-1 flex-col bg-frame">
      <a
        href="#main"
        className="sr-only z-50 rounded-md bg-background px-3 py-2 text-body font-medium focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:ring-2 focus:ring-ring"
      >
        {t.nav.skipToContent}
      </a>
      <header className="sticky top-0 z-40 flex min-h-14 flex-none flex-wrap items-center gap-1 bg-frame px-3 md:gap-3 md:px-4">
        <MobileNav entries={entries} groups={visible} />
        <Link
          to="/"
          aria-label={t.nav.home}
          className="inline-flex h-11 flex-none items-center rounded-md px-1 outline-none transition-transform duration-(--dur-fast) ease-(--ease-out) focus-visible:ring-2 focus-visible:ring-ring motion-safe:active:scale-[0.97] fine:h-9"
        >
          <Wordmark className="h-7" />
        </Link>
        <span aria-hidden="true" className="mx-1 hidden h-5 w-px bg-border md:block" />
        <DesktopNav entries={entries} groups={visible} />
        <div className="ml-auto flex min-w-0 flex-auto flex-wrap items-center justify-end gap-1 md:gap-2">
          {search && (
            <>
              <div className="hidden w-48 max-w-xs min-w-0 grow xl:block">{search}</div>
              {/* Below xl the box lives at the top of /search; the band keeps a door to it. */}
              <Tooltip label={t.nav.searchAll} shortcut="/">
                <Link
                  to="/search"
                  // On /search itself the door keeps the query instead of wiping it.
                  search={onSearch ? true : {}}
                  aria-label={t.nav.searchAll}
                  className={cn(bandIconButton, "xl:hidden")}
                >
                  <Search aria-hidden="true" data-icon-motion="tilt" />
                </Link>
              </Tooltip>
            </>
          )}
          <InterfaceCluster />
          <div className="hidden md:block">
            <UserMenu />
          </div>
        </div>
      </header>
      {/* The sheet: the page's own <main> lives inside. view-transition-name lets route changes
          cross-fade this region only (styles.css). */}
      <div className="flex min-w-0 flex-1 flex-col bg-background [view-transition-name:page] md:mx-2 md:mb-2 md:rounded-sheet md:border md:border-border">
        {banner}
        {children}
      </div>
    </div>
  );
}
