import { LayoutDashboard, ShieldAlert } from "lucide-react";
import { card } from "@/shared/config/recipes";
import { useMessages } from "@/shared/lib/i18n";
import { cn } from "@/shared/lib/utils";
import { Page, PageHeader, Section } from "@/shared/ui/page";
import { Skeleton } from "@/shared/ui/skeleton";
import { overviewMessages } from "../messages";
import { ChartSkeleton } from "./chart-card";
import { NeedsAttentionSkeleton } from "./needs-attention";
import { RangeSwitch } from "./range-switch";
import { StatTilesSkeleton } from "./stat-tiles";

/** The overview before its chunk and data arrive: the final layout, bars where the values go. */
export function OverviewSkeleton() {
  const t = useMessages(overviewMessages);
  return (
    <Page className="pending-in" aria-busy="true">
      <PageHeader
        title={t.title}
        icon={<LayoutDashboard />}
        description={t.description}
        actions={<RangeSwitch />}
      />
      <p role="status" className="sr-only">
        {t.loading}
      </p>
      <div className="flex flex-col gap-10">
        <StatTilesSkeleton />
        <div className="grid gap-4 lg:grid-cols-2">
          {[t.charts.reads.title, t.charts.spend.title, t.charts.jobs.title, t.top.title].map(
            (title) => (
              <div key={title} className={cn(card, "p-4")}>
                <h3 className="text-section font-semibold">{title}</h3>
                <Skeleton className="mt-1 h-[2.125rem] w-28" />
                <div className="mt-4">
                  <ChartSkeleton />
                  <Skeleton className="mt-2 h-4.5 w-3/4" />
                </div>
              </div>
            ),
          )}
        </div>
        <Section title={t.attention.title} icon={<ShieldAlert />}>
          <NeedsAttentionSkeleton />
        </Section>
      </div>
    </Page>
  );
}
