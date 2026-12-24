import { Link } from "@tanstack/react-router";
import { useMessages } from "@/shared/lib/i18n";
import {
  Breadcrumb,
  BreadcrumbItem,
  BreadcrumbLink,
  BreadcrumbList,
  BreadcrumbPage,
  BreadcrumbSeparator,
} from "@/shared/ui/breadcrumb";
import { messages } from "../messages";

export interface Props {
  owner: string;
  repo: string;
  /** The library's ID (`/owner/repo`), title and `logo` (its version), for the header. */
  libraryId: string;
  title?: string | undefined;
  logo?: string | null | undefined;
}

export function SharingBreadcrumb({ owner, repo, libraryId }: Omit<Props, "title" | "logo">) {
  const t = useMessages(messages);
  return (
    <Breadcrumb>
      <BreadcrumbList>
        <BreadcrumbItem>
          <BreadcrumbLink asChild>
            <Link to="/">{t.page.libraries}</Link>
          </BreadcrumbLink>
        </BreadcrumbItem>
        <BreadcrumbSeparator />
        <BreadcrumbItem>
          <BreadcrumbLink asChild className="font-mono text-small">
            <Link to="/libraries/$owner/$repo" params={{ owner, repo }}>
              {libraryId}
            </Link>
          </BreadcrumbLink>
        </BreadcrumbItem>
        <BreadcrumbSeparator />
        <BreadcrumbItem>
          <BreadcrumbPage>{t.page.title}</BreadcrumbPage>
        </BreadcrumbItem>
      </BreadcrumbList>
    </Breadcrumb>
  );
}
