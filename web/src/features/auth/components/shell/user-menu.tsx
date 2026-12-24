import { Link } from "@tanstack/react-router";
import { KeyRound, LogOut } from "lucide-react";
import { useMessages } from "@/shared/lib/i18n";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/shared/ui/dropdown-menu";
import { useSession } from "../../hooks/use-session";
import { messages, roleName } from "../../messages";
import { SignOutFailed, useShellSignOut } from "./sign-out";

function initials(name: string): string {
  return name.slice(0, 1).toUpperCase() || "?";
}

export function UserMenu() {
  const session = useSession();
  const account = session?.account;
  const t = useMessages(messages);
  const { pending, failed, run } = useShellSignOut();
  if (!account) return null;
  // Cloudflare Access signs this browser in on every request: ending only the ExactDocs session
  // would sign it straight back in. Access's own logout ends both.
  const accessSignOut = session?.source === "cloudflare_access" ? session.sign_out_url : null;
  return (
    <DropdownMenu>
      <DropdownMenuTrigger
        aria-label={t.account.menuLabel(account.username)}
        className="inline-flex h-11 min-w-0 cursor-pointer items-center gap-2 rounded-md px-1.5 text-body outline-none transition-[background-color,scale] duration-(--dur-fast) ease-(--ease-out) focus-visible:ring-2 focus-visible:ring-ring motion-safe:active:scale-[0.97] data-[state=open]:bg-band-hover fine:h-9 can-hover:hover:bg-band-hover xl:pr-2.5"
      >
        <span
          aria-hidden="true"
          className="inline-flex size-7 flex-none items-center justify-center rounded-full bg-primary text-small font-semibold text-primary-foreground"
        >
          {initials(account.username)}
        </span>
        <span className="hidden max-w-24 truncate font-medium xl:inline 2xl:max-w-40">
          {account.username}
        </span>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-60">
        <DropdownMenuLabel className="font-normal">
          <span className="block truncate text-body font-medium">{account.username}</span>
          <span className="block text-small text-muted-foreground capitalize">
            {roleName(t.roles, account.role)}
          </span>
        </DropdownMenuLabel>
        <DropdownMenuSeparator />
        <DropdownMenuItem asChild>
          <Link to="/account">
            <KeyRound aria-hidden="true" data-icon-motion="tilt" />
            {t.account.accountAndTokens}
          </Link>
        </DropdownMenuItem>
        <DropdownMenuSeparator />
        {accessSignOut ? (
          <DropdownMenuItem asChild>
            <a href={accessSignOut} title={t.signOut.accessHint}>
              <LogOut aria-hidden="true" data-icon-motion="forward" />
              {t.signOut.action}
            </a>
          </DropdownMenuItem>
        ) : (
          <DropdownMenuItem
            disabled={pending}
            onSelect={(event) => {
              event.preventDefault();
              void run();
            }}
          >
            <LogOut aria-hidden="true" data-icon-motion="forward" />
            {t.signOut.action}
          </DropdownMenuItem>
        )}
        <SignOutFailed failed={failed} />
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
