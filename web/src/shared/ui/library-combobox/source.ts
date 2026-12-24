import { keepPreviousData, type QueryKey, useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { IDLE_LIBRARY_CHOICES, LIBRARY_SEARCH_DEBOUNCE_MS } from "@/shared/config/ui";
import type { LibraryChoicesQuery, LibraryComboboxProps, LibraryOption } from "./options";

/* The libraries that match the typed text, from the feature's `options` or its `query`. */

const matches = (option: LibraryOption, text: string) => {
  const needle = text.toLowerCase();
  return (
    option.id.toLowerCase().includes(needle) ||
    (option.title?.toLowerCase().includes(needle) ?? false)
  );
};

/** The text after it has rested for `ms`. */
function useDebounced(text: string, ms: number): string {
  const [rested, setRested] = useState(text);
  useEffect(() => {
    const timer = setTimeout(() => setRested(text), ms);
    return () => clearTimeout(timer);
  }, [text, ms]);
  return rested;
}

type Status = "pending" | "error" | "ready";

export interface Source {
  status: Status;
  /** The libraries that match the text, in the API's order. */
  all: readonly LibraryOption[];
  /** Every match, when `all` was cut short. */
  total: number | undefined;
  /** The list is every library there is to offer (no text, not cut short). */
  complete: boolean;
  fetching: boolean;
  retry: () => void;
}

/** The libraries to show for the text: the feature's `options`, or its `query` once opened. */
export function useSource<K extends QueryKey>(
  props: LibraryComboboxProps<K>,
  opened: boolean,
  typed: string,
): Source {
  const rested = useDebounced(typed, LIBRARY_SEARCH_DEBOUNCE_MS);
  // The feature's key type only matters to the feature: here any key will do.
  const asked = (props.query && opened ? props.query(rested) : undefined) as
    | LibraryChoicesQuery
    | undefined;
  const fetched = useQuery(
    asked ? { ...asked, placeholderData: keepPreviousData, retry: false } : IDLE_LIBRARY_CHOICES,
  );
  if (!props.query) return fromOptions(props, typed);
  // While the answer is for older text, it is filtered here so the list follows the keys.
  const local = fetched.isPlaceholderData || rested !== typed;
  return finish(
    {
      status: statusOf(fetched.isError, fetched.data !== undefined),
      all: filtered(fetched.data?.options ?? [], local ? typed : ""),
      total: local ? undefined : fetched.data?.total,
      fetching: fetched.isFetching,
      retry: () => void fetched.refetch(),
    },
    typed,
  );
}

const statusOf = (failed: boolean, ready: boolean): Status =>
  failed ? "error" : ready ? "ready" : "pending";

const filtered = (list: readonly LibraryOption[], text: string) =>
  text ? list.filter((o) => matches(o, text)) : list;

/** Options the feature passed, with its own loading and failure. */
function fromOptions<K extends QueryKey>(props: LibraryComboboxProps<K>, typed: string): Source {
  const { options, loading = false, failed = false, onRetry } = props;
  return finish(
    {
      status: statusOf(failed, !loading && options !== undefined),
      all: filtered(options ?? [], typed),
      total: undefined,
      fetching: false,
      retry: () => onRetry?.(),
    },
    typed,
  );
}

function finish(source: Omit<Source, "complete">, typed: string): Source {
  const complete = !typed && source.status === "ready" && (source.total ?? 0) <= source.all.length;
  return { ...source, complete };
}
