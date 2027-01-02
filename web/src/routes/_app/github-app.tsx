import { createFileRoute, useNavigate } from "@tanstack/react-router";
import { useCallback } from "react";
import { NotFound, useSession } from "@/features/auth";
import { GitHubAppPage, parseSetupReturn } from "@/features/github-app";
import { keepAddress } from "@/features/libraries";

// Operators only (the API answers anyone else 403). GitHub sends the browser back here with the
// `code` and `state` of an app it created. The add form starts with the address of a chosen repository.
export const Route = createFileRoute("/_app/github-app")({
  validateSearch: parseSetupReturn,
  component: function GitHubApp() {
    const returned = Route.useSearch();
    const navigate = useNavigate();
    const forget = useCallback(
      () => void navigate({ to: "/github-app", search: {}, replace: true }),
      [navigate],
    );
    if (useSession()?.account?.role !== "admin") return <NotFound />;
    return (
      <GitHubAppPage returned={returned} onReturnTaken={forget} onAddRepository={keepAddress} />
    );
  },
});
