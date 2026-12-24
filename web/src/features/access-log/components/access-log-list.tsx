import { useNavigate } from "@tanstack/react-router";
import { ArrowRight, ListFilter, ScrollText, UserRound, Users } from "lucide-react";
import { useId, useMemo } from "react";
import { useLanguage, useMessages } from "@/shared/lib/i18n";
import { DataTable } from "@/shared/ui/data-table/data-table";
import { DataTablePagination } from "@/shared/ui/data-table/pagination";
import type { RowAction } from "@/shared/ui/data-table/row-actions";
import { SearchFilter } from "@/shared/ui/data-table/search-filter";
import type { ServerSource } from "@/shared/ui/data-table/server-pages";
import type { TableConfig } from "@/shared/ui/data-table/table-search";
import { DataTableToolbar } from "@/shared/ui/data-table/toolbar";
import { useDataTable } from "@/shared/ui/data-table/use-data-table";
import { LibraryCombobox } from "@/shared/ui/library-combobox";
import { filterLibrariesQueryOptions } from "../api/access-log-query";
import { messages } from "../messages";
import {
  type AccessEvent,
  type AccessLogView,
  explainAccessLogError,
  isLibraryId,
} from "../model/access-log";
import { columnsOf, sentenceOf } from "./table/columns";
import { filtersOf, paramsOf } from "./table/filters";
import { CustomDates } from "./when-filter";

/*
 * The access log as a table (blocks-map §2.3, "Access log"): who changed access, how and when,
 * newest first unless sorted by another header (when, library, change), numbered pages by offset,
 * and the filters in the URL: the changes, who made them, whom they were about, when (a preset or
 * custom days) and, for operators, the library. A new sort starts from page 1 with a new request,
 * since a cursor is made for one sort. On a phone each row is a card titled by the event's sentence.
 */

interface Props {
  view: AccessLogView;
  config: TableConfig;
  source: ServerSource<AccessEvent>;
  /** The operators' log of every library: a library filter, and each event names its library. */
  everyLibrary?: boolean;
}

/** The access log: who changed access, how and when, newest first unless sorted, a page at a time. */
export function AccessLogTable({ view, config, source, everyLibrary = false }: Props) {
  const id = useId();
  const t = useMessages(messages);
  const language = useLanguage();
  const navigate = useNavigate();
  const columns = useMemo(() => columnsOf(t, everyLibrary), [t, everyLibrary]);
  const filters = useMemo(() => filtersOf(t, language, view.when), [t, language, view.when]);
  const params = useMemo(() => paramsOf(t, everyLibrary), [t, everyLibrary]);
  const model = useDataTable({
    config,
    search: view,
    columns,
    getRowId: (event) => event.id,
    filters,
    params,
    source,
  });

  const actions = (event: AccessEvent): RowAction<AccessEvent>[] => {
    const [, owner = "", repo = ""] = event.library.split("/");
    const { actor, subject } = event;
    return [
      ...(everyLibrary && event.library && event.change !== "library_deleted"
        ? [
            {
              id: "open",
              label: t.list.actions.openLibrary,
              icon: ArrowRight,
              motion: "forward" as const,
              onSelect: () =>
                void navigate({ to: "/libraries/$owner/$repo", params: { owner, repo } }),
            },
          ]
        : []),
      ...(everyLibrary && event.library
        ? [
            {
              id: "library-entries",
              label: t.list.actions.libraryEntries,
              icon: ListFilter,
              motion: "tilt" as const,
              onSelect: () => model.setParam("library", event.library),
            },
          ]
        : []),
      // The log names a person as it shows them (a username, or the ID of a removed account),
      // which is what the filters take. Changes the instance made name nobody.
      ...(actor
        ? [
            {
              id: "actor-entries",
              label: t.list.actions.actorEntries,
              icon: UserRound,
              motion: "tilt" as const,
              onSelect: () => model.setParam("actor", actor),
            },
          ]
        : []),
      ...(subject && event.change !== "library_deleted"
        ? [
            {
              id: "subject-entries",
              label:
                event.kind === "group"
                  ? t.list.actions.groupEntries
                  : t.list.actions.subjectEntries,
              icon: event.kind === "group" ? Users : UserRound,
              motion: "tilt" as const,
              onSelect: () => model.setParam("subject", subject),
            },
          ]
        : []),
    ];
  };

  return (
    <>
      <DataTableToolbar model={model}>
        <CustomDates model={model} />
        {/* The text fields on a row of their own, under the buttons and Columns, top-aligned:
            the library's hint hangs below its box without pushing the others' boxes down. */}
        <div className="order-last flex basis-full flex-wrap items-start gap-2">
          {everyLibrary && (
            <LibraryCombobox
              label={t.list.library}
              hint={t.list.libraryHint}
              query={filterLibrariesQueryOptions}
              custom={isLibraryId}
              value={model.param("library")}
              onChange={(library) => model.setParam("library", library)}
              className="flex-1 basis-60"
            />
          )}
          <SearchFilter
            id={`${id}-actor`}
            label={t.list.actor}
            placeholder={t.list.actorPlaceholder}
            value={model.param("actor")}
            onCommit={(actor) => model.setParam("actor", actor)}
          />
          <SearchFilter
            id={`${id}-subject`}
            label={t.list.subject}
            placeholder={t.list.subjectPlaceholder}
            value={model.param("subject")}
            onCommit={(subject) => model.setParam("subject", subject)}
          />
        </div>
      </DataTableToolbar>
      <DataTable
        model={model}
        label={t.list.label}
        rowActions={actions}
        rowLabel={(event) =>
          event.library
            ? t.list.row(sentenceOf(event, language), event.library)
            : sentenceOf(event, language)
        }
        empty={{ icon: ScrollText, title: t.list.emptyTitle, body: t.list.emptyBody }}
        noMatch={{ title: t.list.noMatchTitle, body: t.list.noMatch }}
        errorMessage={`${t.list.loadFailed} ${explainAccessLogError(model.error, language)}`}
      />
      <DataTablePagination model={model} />
    </>
  );
}
