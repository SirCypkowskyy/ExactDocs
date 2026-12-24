import { createFileRoute } from "@tanstack/react-router";
import { RouteError } from "@/features/auth";
import {
  LibrariesPage,
  LibrariesSkeleton,
  librariesPageQueryOptions,
  parseListView,
} from "@/features/libraries";

export const Route = createFileRoute("/_app/")({
  validateSearch: parseListView,
  loaderDeps: ({ search }) => search,
  // Entering the page waits for its first rows. Another search, filter or page keeps this one on
  // screen: the table asks for the new rows itself and shows its own busy and failed states.
  loader: ({ context, deps, cause }) =>
    cause === "stay"
      ? undefined
      : context.queryClient.ensureQueryData(librariesPageQueryOptions(deps)),
  pendingMs: 150,
  pendingComponent: LibrariesSkeleton,
  errorComponent: (props) => <RouteError {...props} wide />,
  component: LibrariesPage,
});
