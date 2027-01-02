import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { CircleCheck, Plus } from "lucide-react";
import { useId } from "react";
import { useMessages } from "@/shared/lib/i18n";
import { buttonVariants } from "@/shared/ui/button";
import { latestJobsQueryOptions } from "../api/libraries-query";
import { inlineLink } from "../constants";
import { addMessages } from "../messages/add";
import { listMessages } from "../messages/list";
import type { AddedLibrary } from "../model/add-library";

export function AddLibraryLink() {
  const t = useMessages(listMessages);
  return (
    <Link to="/libraries/new" data-tour="add-library" className={buttonVariants()}>
      <Plus aria-hidden="true" data-icon-motion="turn" />
      {t.addLibrary}
    </Link>
  );
}

/** `/owner/repo` as a link to that library's page, named so it reads well out of context too. */
function LibraryLink({ id }: { id: string }) {
  const t = useMessages(addMessages).address;
  const [owner = "", repo = ""] = id.slice(1).split("/");
  return (
    <Link to="/libraries/$owner/$repo" params={{ owner, repo }} className={inlineLink}>
      {t.openLibrary(id)}
    </Link>
  );
}

/**
 * The library that is there already. Someone who adds it again because no GitHub App reads it any
 * more is led to where it gets its access back.
 */
export function TakenLinks({ id }: { id: string }) {
  const t = useMessages(addMessages).address;
  const lost = useQuery(latestJobsQueryOptions()).data?.no_access.includes(id);
  const [owner = "", repo = ""] = id.slice(1).split("/");
  return (
    <>
      <LibraryLink id={id} />
      {lost && (
        <>
          {". "}
          {t.takenLost}{" "}
          <Link
            to="/libraries/$owner/$repo/settings"
            params={{ owner, repo }}
            hash="access-heading"
            className={inlineLink}
          >
            {t.restoreAccess}
          </Link>
        </>
      )}
    </>
  );
}

/**
 * An add that succeeded after the form moved on (the address or the access was edited while it
 * was in flight): the form stays as the user left it, and this names the library and its job.
 * The live region is always mounted, so screen readers announce the text when it arrives.
 */
export function AddedNotice({ added }: { added: AddedLibrary | undefined }) {
  const t = useMessages(addMessages).added;
  const jobs = useMessages(listMessages).actions.jobs;
  const title = useId();
  return (
    <div role="status" aria-labelledby={added && title}>
      {added && (
        <p className="reveal mb-5 flex items-start gap-2 rounded-md bg-route-soft px-3 py-2.5 text-body">
          <CircleCheck
            aria-hidden="true"
            data-icon-motion="draw"
            className="mt-0.5 size-4 shrink-0 text-route"
          />
          <span>
            <span id={title} className="font-medium">
              {t.toast(added.library_id)}
            </span>{" "}
            {t.description(added.ref)}{" "}
            <Link
              to="/jobs"
              search={{ library: added.library_id, version: added.ref }}
              className={inlineLink}
            >
              {jobs}
            </Link>
          </span>
        </p>
      )}
    </div>
  );
}
