import type { QueryKey, UseQueryOptions } from "@tanstack/react-query";
import type { ReactNode } from "react";

/* What the library combobox is given: the libraries, a feature's query for them, its props. */

/** One library as the picker shows it. */
export interface LibraryOption {
  /** `/owner/repo`. */
  id: string;
  /** The display name, shown muted after the ID when it says more than the ID. */
  title?: string | undefined;
  /** The library's `logo` as the API sends it (its version), or null. */
  logo?: string | null | undefined;
  /** Something at the row's end, e.g. a match count (its meaning in `detailLabel`). */
  detail?: ReactNode;
  /** `detail` in words for a screen reader ("3 matches"). */
  detailLabel?: string | undefined;
}

/** What a `query` gives: the libraries that match, and how many match in all when it is more. */
export interface LibraryChoices {
  options: readonly LibraryOption[];
  /** Every match, when the list was cut short (a page of the API). */
  total?: number | undefined;
}

/** A feature's queryOptions for the libraries matching some text. */
export type LibraryChoicesQuery<K extends QueryKey = QueryKey> = UseQueryOptions<
  LibraryChoices,
  Error,
  LibraryChoices,
  K
>;

interface BaseProps<K extends QueryKey> {
  /** What is chosen ("Library", "Libraries"): the field's label, or the filter button's name. */
  label: string;
  /**
   * `field`: a labelled form control (the label above, the choice in the box, chips under it).
   * `filter`: an outline button for a table toolbar, like a faceted filter.
   */
  variant?: "field" | "filter";
  /** The trigger's text while nothing is chosen ("All libraries"). */
  placeholder?: string | undefined;
  /** Help under a field. */
  hint?: ReactNode;
  /** The libraries, when the feature already has them (with its query's `loading` and `failed`). */
  options?: readonly LibraryOption[] | undefined;
  /** `options` are still on their way. */
  loading?: boolean | undefined;
  /** `options` could not be loaded; `onRetry` asks again. */
  failed?: boolean | undefined;
  onRetry?: (() => void) | undefined;
  /** Or the feature's query for the libraries matching some text (debounced). */
  query?: ((text: string) => LibraryChoicesQuery<K>) | undefined;
  /** Offer the typed text itself when it passes (e.g. a removed library's `/owner/repo`). */
  custom?: ((text: string) => boolean) | undefined;
  /** A trigger of the caller's own (a "+3 more" button); it is given the popover's behaviour. */
  children?: ReactNode;
  /** The trigger's `id` (a field's label points at it). */
  id?: string | undefined;
  className?: string | undefined;
}

interface SingleProps<K extends QueryKey> extends BaseProps<K> {
  multiple?: false;
  value: string | undefined;
  onChange: (id: string | undefined) => void;
}

interface MultipleProps<K extends QueryKey> extends BaseProps<K> {
  multiple: true;
  value: readonly string[];
  onChange: (ids: string[]) => void;
}

export type LibraryComboboxProps<K extends QueryKey = QueryKey> = SingleProps<K> | MultipleProps<K>;
