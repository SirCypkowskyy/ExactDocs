import type { Listed } from "@/shared/lib/use-repository-refs";

/** Not asked at all (a private repository with no credential at hand): only typing is left. */
export const NOT_ASKED: Listed = {
  data: undefined,
  isPending: false,
  isError: true,
  error: undefined,
  isFetching: false,
  refetch: () => undefined,
};
