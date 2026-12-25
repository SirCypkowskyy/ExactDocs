import { useNavigate, useSearch } from "@tanstack/react-router";
import { Activity, ArrowRight, Ban, Copy, ListFilter } from "lucide-react";
import { useMemo, useState } from "react";
import { useMessages } from "@/shared/lib/i18n";
import { useNow } from "@/shared/lib/use-now";
import { usePageTitle } from "@/shared/lib/use-page-title";
import { DataTable } from "@/shared/ui/data-table/data-table";
import { DataTablePagination } from "@/shared/ui/data-table/pagination";
import type { RowAction } from "@/shared/ui/data-table/row-actions";
import { DataTableToolbar } from "@/shared/ui/data-table/toolbar";
import { useDataTable } from "@/shared/ui/data-table/use-data-table";
import { LibraryCombobox } from "@/shared/ui/library-combobox";
import { Page, PageHeader } from "@/shared/ui/page";
import { copyText } from "@/shared/ui/states/copy-text";
import { jobsSource, pickerLibrariesQueryOptions } from "../api/libraries-query";
import { JOBS_TABLE } from "../constants";
import { jobsHelp } from "../help";
import { jobsMessages } from "../messages/jobs";
import { parseJobsView } from "../model/jobs-view";
import { type Job, sessionEnded } from "../model/library";
import { AddLibraryLink } from "./add-library-link";
import { CancelJobDialog } from "./cancel-job-dialog";
import { columnsOf, filtersOf, paramsOf } from "./jobs/columns";
import { nameOf } from "./jobs/words";

/*
 * Every job the caller may see (blocks-map §2.3, the DataTable v2 pilot): numbered pages sorted
 * and filtered by the server, the view in the URL, row actions in a kebab and a context menu.
 */

const live = (job: Job) => job.state === "queued" || job.state === "running";

export function JobsPage() {
  const view = parseJobsView(useSearch({ strict: false }) as Record<string, unknown>);
  const t = useMessages(jobsMessages);
  const heading = usePageTitle(t.title);
  const navigate = useNavigate();
  const now = useNow();
  const columns = useMemo(() => columnsOf(t), [t]);
  const filters = useMemo(() => filtersOf(t), [t]);
  const params = useMemo(() => paramsOf(t), [t]);
  const model = useDataTable({
    config: JOBS_TABLE,
    search: view,
    columns,
    getRowId: (job) => job.id,
    filters,
    params,
    source: jobsSource(view, now),
  });
  const [cancelling, setCancelling] = useState<Job>();
  if (sessionEnded(model)) throw model.error;

  const actions = (job: Job): RowAction<Job>[] => {
    const [, owner = "", repo = ""] = job.library.split("/");
    return [
      {
        id: "open",
        label: t.actions.open,
        icon: ArrowRight,
        motion: "forward",
        onSelect: () => void navigate({ to: "/libraries/$owner/$repo", params: { owner, repo } }),
      },
      {
        id: "library-jobs",
        label: t.actions.libraryJobs,
        icon: ListFilter,
        motion: "tilt",
        onSelect: () => model.setParam("library", job.library),
      },
      {
        id: "copy-id",
        label: t.actions.copyId,
        icon: Copy,
        motion: "pop",
        onSelect: () => void copyText(job.id, t.actions.copied),
      },
      ...(job.cancellable && live(job) && !job.cancelled_at
        ? [
            {
              id: "cancel",
              label: t.actions.cancel,
              icon: Ban,
              motion: "warn" as const,
              destructive: true,
              group: true,
              onSelect: () => setCancelling(job),
            },
          ]
        : []),
    ];
  };

  return (
    <Page width="wide">
      <PageHeader
        title={t.title}
        icon={<Activity />}
        headingRef={heading}
        help={jobsHelp}
        description={
          model.total !== undefined && (
            <p role="status" className="num">
              {t.count(model.total)}
            </p>
          )
        }
      />
      <div data-tour="jobs-toolbar">
        <DataTableToolbar model={model} search={{ label: t.find, placeholder: t.findPlaceholder }}>
          <LibraryCombobox
            variant="filter"
            label={t.columns.library}
            query={pickerLibrariesQueryOptions}
            value={model.param("library")}
            onChange={(library) => model.setParam("library", library)}
          />
        </DataTableToolbar>
      </div>
      <div data-tour="jobs-table">
        <DataTable
          model={model}
          label={t.title}
          rowActions={actions}
          rowLabel={(job) =>
            t.row(job.library, job.version ?? t.allVersions, nameOf(t.kinds, job.kind))
          }
          empty={{ icon: Activity, ...t.empty, action: <AddLibraryLink /> }}
          noMatch={t.noMatch}
          errorMessage={t.loadFailed}
        />
      </div>
      <DataTablePagination model={model} />
      <CancelJobDialog job={cancelling} onClose={() => setCancelling(undefined)} />
    </Page>
  );
}
