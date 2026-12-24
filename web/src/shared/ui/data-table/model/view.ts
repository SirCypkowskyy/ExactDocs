import { useNavigate } from "@tanstack/react-router";
import type { SortingState, Updater } from "@tanstack/react-table";
import { useEffect, useEffectEvent } from "react";
import { type PageSize, rememberSize, sortOf, type TableConfig, valuesOf } from "../table-search";
import type { TableFilter, TableParam } from "./types";

/* The view (`q`, filters, sort, page, size): how it is read, and written to the URL. */

type Patch = Record<string, string | number | undefined>;

/** Writes part of the view (to the URL, or to the component in local mode). */
export type Write = (patch: Patch, keepPage: boolean) => void;

/** Applies part of the view in the URL's form (`a,b` lists, no empty values). */
export function patched(prev: Record<string, unknown>, patch: Patch, keepPage: boolean) {
  const next: Record<string, unknown> = { ...prev, ...patch };
  if (!keepPage) delete next.page;
  for (const [key, value] of Object.entries(next)) {
    if (Array.isArray(value)) next[key] = value.length ? value.join(",") : undefined;
    if (next[key] === undefined || next[key] === "") delete next[key];
  }
  return next;
}

/** Writes part of the view to the URL. */
export function useWriteSearch(): Write {
  const navigate = useNavigate();
  return (patch, keepPage) =>
    // The current path and its hash (a section the page scrolled to); only its search changes.
    // Scroll stays where it is (pagination scrolls the table's own top into view).
    void navigate({
      search: (prev: Record<string, unknown>) => patched(prev, patch, keepPage),
      hash: true,
      replace: true,
      resetScroll: false,
    } as never);
}

/** The size as the URL writes it: left out at the default, so most links stay short. */
export const sizeParam = (size: PageSize) => (size === 20 ? undefined : size);

/** A page past the end (rows went away, a hand-edited URL): show the last one instead. */
export function useClampPage(
  ready: boolean,
  page: number,
  pageCount: number,
  goTo: (page: number) => void,
) {
  const clamp = useEffectEvent(() => goTo(pageCount));
  useEffect(() => {
    if (ready && page > pageCount) clamp();
  }, [ready, page, pageCount]);
}

/** The setters of the view: each writes the URL, and all but paging go back to page 1. */
export function viewSetters(
  write: Write,
  config: TableConfig,
  size: PageSize,
  filters: readonly TableFilter[],
  params: readonly TableParam[],
  qParam = "q",
) {
  const keep = sizeParam(size);
  return {
    setQ: (q: string | undefined) => write({ [qParam]: q, size: keep }, false),
    setFilter: (id: string, values: readonly string[]) =>
      write({ [id]: values.length ? values.join(",") : undefined, size: keep }, false),
    setParam: (id: string, value: string | undefined) => write({ [id]: value, size: keep }, false),
    clearFilters: () =>
      write(
        Object.fromEntries([
          [qParam, undefined],
          ...filters.map((f) => [f.id, undefined]),
          ...params.map((p) => [p.id, undefined]),
          ["size", keep],
        ]),
        false,
      ),
    setSize: (next: PageSize) => {
      rememberSize(config, next);
      write({ size: sizeParam(next) }, false);
    },
  };
}

/** Any filter (the search box included) narrows the list. */
export const isFiltered = (
  values: Readonly<Record<string, unknown>>,
  filters: readonly TableFilter[],
  params: readonly TableParam[],
) =>
  Boolean(values.q) ||
  filters.some((f) => valuesOf(values[f.id]).length > 0) ||
  params.some((p) => values[p.id] !== undefined);

/** The sort as the API writes it, from the header the person pressed. */
export function sortWriter(write: Write, sorting: SortingState, defaultSort: string | undefined) {
  return (updater: Updater<SortingState>) => {
    const sort = sortOf(typeof updater === "function" ? updater(sorting) : updater);
    write({ sort: sort === defaultSort ? undefined : sort }, false);
  };
}

/** A narrowing parameter's value from the URL, when it has one. */
export const paramOf = (values: Readonly<Record<string, unknown>>, id: string) => {
  const value = values[id];
  return typeof value === "string" && value ? value : undefined;
};
