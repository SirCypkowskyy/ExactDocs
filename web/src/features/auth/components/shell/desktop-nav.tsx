import { Link } from "@tanstack/react-router";
import { useMessages } from "@/shared/lib/i18n";
import {
  NavigationMenu,
  NavigationMenuContent,
  NavigationMenuItem,
  NavigationMenuLink,
  NavigationMenuList,
  NavigationMenuPlainLink,
  NavigationMenuTrigger,
  navigationMenuTriggerStyle,
} from "@/shared/ui/navigation-menu";
import { messages } from "../../messages";
import { EntryRow } from "./entry-row";
import { type Entry, type Group, useCurrent } from "./places";

export function DesktopNav({ entries, groups }: { entries: Entry[]; groups: Group[] }) {
  const current = useCurrent();
  const t = useMessages(messages);
  return (
    <NavigationMenu aria-label={t.nav.main} className="hidden md:flex">
      <NavigationMenuList>
        {entries.map((entry) => (
          <NavigationMenuItem key={entry.to}>
            <NavigationMenuPlainLink asChild active={current(entry.to)}>
              <Link to={entry.to} className={navigationMenuTriggerStyle()}>
                <entry.icon aria-hidden="true" className="size-4" />
                {entry.label}
              </Link>
            </NavigationMenuPlainLink>
          </NavigationMenuItem>
        ))}
        {groups.map((group) => {
          const lit = group.items.some((entry) => current(entry.to));
          return (
            <NavigationMenuItem key={group.id}>
              <NavigationMenuTrigger data-active={lit || undefined}>
                <group.icon aria-hidden="true" className="size-4" />
                {group.label}
              </NavigationMenuTrigger>
              <NavigationMenuContent>
                <ul className="grid w-[23rem] gap-0.5">
                  {group.items.map((entry) => (
                    <li key={entry.to}>
                      <NavigationMenuLink asChild active={current(entry.to)}>
                        <Link to={entry.to}>
                          <EntryRow entry={entry} />
                        </Link>
                      </NavigationMenuLink>
                    </li>
                  ))}
                </ul>
              </NavigationMenuContent>
            </NavigationMenuItem>
          );
        })}
      </NavigationMenuList>
    </NavigationMenu>
  );
}
