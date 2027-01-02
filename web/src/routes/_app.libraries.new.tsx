import { createFileRoute, useNavigate } from "@tanstack/react-router";
import { useCallback } from "react";
import { RouteError, useSession } from "@/features/auth";
import {
  ConnectApp,
  parseSetupReturn,
  RepositoryPicker,
  useSetupReturn,
} from "@/features/github-app";
import { AddLibraryPage } from "@/features/libraries";

// An admin can connect a GitHub App right in the form: GitHub sends the browser back here with the
// `code` and `state` of the app it created.
export const Route = createFileRoute("/_app/libraries/new")({
  validateSearch: parseSetupReturn,
  errorComponent: (props) => <RouteError {...props} wide />,
  component: function AddLibrary() {
    const session = useSession();
    const navigate = useNavigate();
    const forget = useCallback(
      () => void navigate({ to: "/libraries/new", search: {}, replace: true }),
      [navigate],
    );
    const finish = useSetupReturn(Route.useSearch(), forget);
    const operator = session?.account?.role === "admin";
    return (
      <AddLibraryPage
        operator={operator}
        picker={operator ? (onPick) => <RepositoryPicker onPick={onPick} /> : undefined}
        connectApp={(inForm) => (
          <ConnectApp returnPath="/libraries/new" finish={finish} {...inForm} />
        )}
      />
    );
  },
});
