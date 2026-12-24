import { useQuery } from "@tanstack/react-query";
import { HttpError } from "@/shared/lib/http";
import { useLanguage } from "@/shared/lib/i18n";
import { failureReason } from "@/shared/ui/states/failure";
import { importJobQueryOptions } from "../api/add-library";
import { addMessages } from "../messages/add";
import { progressMessages } from "../messages/progress";

/** Why nothing more is asked about a job; without a message, the job is not there any more. */
interface Stopped {
  message?: string;
  link?: { href: string; label: string };
}

/**
 * A job being watched: its last answer, and whether the page still hears about it. A 4xx will not
 * fix itself (the job is gone, the session ended), so polling stops and `stopped` says why; after
 * any other failure it goes on asking, and `lostContact` is true until an answer comes.
 */
export function useImportJob(id: string) {
  const language = useLanguage();
  const { data: job, error, failureReason: retrying } = useQuery(importJobQueryOptions(id));
  const state = job?.state ?? "queued";
  const finished = state === "succeeded" || state === "failed" || state === "cancelled";

  const stoppedBy = (failed: HttpError): Stopped => {
    if (failed.status === 404) return {};
    const { stopped } = progressMessages[language];
    if (failed.status !== 401) return { message: `${stopped} ${failureReason(failed, language)}` };
    const { sessionEnded, signIn } = addMessages[language].errors;
    return { message: `${stopped} ${sessionEnded}`, link: { href: "/sign-in", label: signIn } };
  };

  const refused = !finished && error instanceof HttpError && error.status < 500;
  return {
    job,
    state,
    finished,
    /** The job has counted its work. */
    known: (job?.total ?? 0) > 0,
    stopped: refused ? stoppedBy(error) : undefined,
    lostContact: !finished && !refused && Boolean(error ?? retrying),
  };
}
