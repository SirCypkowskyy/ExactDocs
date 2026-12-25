import { useMessages } from "@/shared/lib/i18n";
import { DataTableSkeleton } from "@/shared/ui/data-table/states";
import { Page, PageHeader } from "@/shared/ui/page";
import { Skeleton } from "@/shared/ui/skeleton";
import { messages } from "../messages";
import { SharingBreadcrumb } from "./sharing-breadcrumb";

/** The grants table as it will stand: the toolbar, then rows of who, kind and role. */
export function GrantsSkeleton() {
  const t = useMessages(messages);
  return (
    <div aria-busy="true" className="pending-in">
      <p role="status" className="sr-only">
        {t.page.loading}
      </p>
      <DataTableSkeleton
        columns={[
          { id: "subject", header: t.table.who, shape: "avatar" },
          { id: "kind", header: t.table.kind, shape: "pill" },
          { id: "role", header: t.table.role, shape: "pill" },
        ]}
        filters={2}
        rows={4}
      />
    </div>
  );
}

/** The sharing page while its library loads (the route's `pendingComponent`). */
export function SharingSkeleton({ owner, repo }: { owner: string; repo: string }) {
  const t = useMessages(messages);
  return (
    <Page aria-busy="true" className="pending-in">
      <PageHeader
        mark={<Skeleton className="size-9 rounded-md" />}
        title={t.page.title}
        description={t.page.description}
        above={<SharingBreadcrumb owner={owner} repo={repo} libraryId={`/${owner}/${repo}`} />}
      />
      <GrantsSkeleton />
    </Page>
  );
}
