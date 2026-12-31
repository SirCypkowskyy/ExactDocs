import { useSuspenseQuery } from "@tanstack/react-query";
import { createFileRoute, useNavigate } from "@tanstack/react-router";
import { useCallback } from "react";
import { RouteError, useSession } from "@/features/auth";
import { LibraryNotFound, libraryQueryOptions } from "@/features/browse";
import { ConnectApp, parseSetupReturn, useSetupReturn } from "@/features/github-app";
import { ImportProgress, JobLine, RestoreAccess, SelectionPreview } from "@/features/libraries";
import {
  LibrarySettingsPage,
  LibrarySettingsSkeleton,
  parseVersionsView,
} from "@/features/library-settings";
import { HttpError } from "@/shared/lib/http";

// The job and preview views come from `libraries`, the page from `library-settings`: a route is where slices meet.
const jobs = { Import: ImportProgress, Line: JobLine, Preview: SelectionPreview };

export const Route = createFileRoute("/_app/libraries/$owner/$repo_/settings")({
  // The versions table's view (search, filters, sort, page, size), so a reload or a shared link
  // keeps it. Not a loader dependency: the table loads its own pages under the page's skeleton.
  // And what GitHub sends an admin back with, who connected an app from the access section.
  validateSearch: (search: Record<string, unknown>) => ({
    ...parseVersionsView(search),
    ...parseSetupReturn(search),
  }),
  loader: ({ context, params }) =>
    context.queryClient.ensureQueryData(libraryQueryOptions(params.owner, params.repo)),
  pendingMs: 150,
  pendingComponent: LibrarySettingsSkeleton,
  errorComponent: function SettingsError(props) {
    const { owner, repo } = Route.useParams();
    if (props.error instanceof HttpError && props.error.status === 404) {
      return <LibraryNotFound owner={owner} repo={repo} />;
    }
    return <RouteError {...props} wide />;
  },
  component: function Settings() {
    const { owner, repo } = Route.useParams();
    const { data } = useSuspenseQuery(libraryQueryOptions(owner, repo));
    const operator = useSession()?.account?.role === "admin";
    const navigate = useNavigate();
    const forget = useCallback(
      () =>
        void navigate({
          to: "/libraries/$owner/$repo/settings",
          params: { owner, repo },
          search: {},
          hash: "access-heading",
          replace: true,
        }),
      [navigate, owner, repo],
    );
    const finish = useSetupReturn(Route.useSearch(), forget);
    return (
      <LibrarySettingsPage
        owner={owner}
        repo={repo}
        library={data}
        jobs={jobs}
        operator={operator}
        restoreAccess={({ synced, ...props }) => (
          <RestoreAccess
            key={synced}
            returned={!finish.isIdle && synced === 0}
            library={data.id}
            url={data.source_url}
            connectApp={(inPlace) => (
              <ConnectApp
                returnPath={`/libraries/${encodeURIComponent(owner)}/${encodeURIComponent(repo)}/settings`}
                finish={finish}
                {...inPlace}
              />
            )}
            {...props}
          />
        )}
      />
    );
  },
});
