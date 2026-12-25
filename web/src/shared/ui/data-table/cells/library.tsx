import { Link } from "@tanstack/react-router";
import type { ReactNode } from "react";
import { libraryLink } from "@/shared/config/data-table";
import { cn } from "@/shared/lib/utils";
import { LibraryMark } from "../../library-mark";

/**
 * A library: its mark, then its mono ID linking to its page. With a title, the title is the link
 * and the ID sits under it; a description adds one muted line from `lg` up.
 */
export function LibraryCell({
  id,
  title,
  description,
  logo,
  size = "sm",
  link = true,
}: {
  id: string;
  title?: string | null | undefined;
  /** One truncated line under the ID, from `lg` up (the libraries list). */
  description?: string | null | undefined;
  /** The library's `logo` from the API (its version); without it the mark is the generic icon. */
  logo?: string | null | undefined;
  size?: "sm" | "md";
  link?: boolean;
}) {
  const [, owner = "", repo = ""] = id.split("/");
  const linked = (children: ReactNode, className: string) =>
    link && owner && repo ? (
      <Link
        to="/libraries/$owner/$repo"
        params={{ owner, repo }}
        className={cn(libraryLink, className)}
      >
        {children}
      </Link>
    ) : (
      <span className={className}>{children}</span>
    );
  if (!title && !description) {
    return (
      <span className="flex min-w-0 items-center gap-2">
        <LibraryMark id={id} logo={logo} size={size} />
        {linked(
          <span title={id} className="block truncate font-mono text-mono">
            {id}
          </span>,
          "min-w-0 max-w-80",
        )}
      </span>
    );
  }
  return (
    <span className={cn("flex min-w-0 items-start", size === "md" ? "gap-3" : "gap-2")}>
      <LibraryMark id={id} logo={logo} size={size} className="mt-0.5" />
      <span className="flex min-w-0 flex-col">
        {linked(title || id, "w-fit font-medium [overflow-wrap:anywhere]")}
        {title && (
          <span className="font-mono text-small text-muted-foreground [overflow-wrap:anywhere]">
            {id}
          </span>
        )}
        {description && (
          <span
            title={description}
            className="max-w-[48ch] truncate text-small text-muted-foreground max-lg:hidden"
          >
            {description}
          </span>
        )}
      </span>
    </span>
  );
}
