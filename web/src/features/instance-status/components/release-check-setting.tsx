import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CircleAlert } from "lucide-react";
import { useLanguage, useMessages } from "@/shared/lib/i18n";
import { PreferenceToggle } from "@/shared/ui/interface-settings/preference-toggle";
import { failureReason } from "@/shared/ui/states/failure";
import { RequestId } from "@/shared/ui/states/load-failed";
import { RetryButton } from "@/shared/ui/states/retry-button";
import { releaseCheckQueryOptions, setReleaseCheck } from "../api/instance-status";
import { messages } from "../messages";

const Problem = ({ text, cause }: { text: string; cause: unknown }) => (
  <p className="flex items-start gap-1.5 font-medium text-destructive-ink">
    <CircleAlert aria-hidden="true" className="mt-0.5 size-4 flex-none" />
    <span className="min-w-0">
      {text}
      <RequestId error={cause} />
    </span>
  </p>
);

/*
 * Overview → the release check's switch (#736), for operators. Off until switched on; when the
 * server's configuration sets `update_check`, the switch shows it and cannot change it.
 */
export function ReleaseCheckSetting() {
  const t = useMessages(messages).releaseCheck;
  const language = useLanguage();
  const queryClient = useQueryClient();
  const check = useQuery(releaseCheckQueryOptions());
  const change = useMutation({
    mutationFn: setReleaseCheck,
    // Two quick flips are sent one after the other, so the last one wins.
    scope: { id: "release-check" },
    onSuccess: (data) => queryClient.setQueryData(releaseCheckQueryOptions().queryKey, data),
  });
  const data = check.data;
  return (
    <PreferenceToggle
      label={t.label}
      // Shown at once; a refusal puts the stored value back and says so.
      checked={change.isPending ? change.variables : (data?.enabled ?? false)}
      disabled={!data || data.configured}
      onChange={(enabled) => change.mutate(enabled)}
      description={
        <>
          <p>{t.description}</p>
          {data?.configured && <p className="mt-2">{t.configured}</p>}
          {check.isLoadingError && (
            <div role="alert" className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1">
              <Problem
                text={`${t.loadFailed} ${failureReason(check.error, language)}`}
                cause={check.error}
              />
              <RetryButton onRetry={check.refetch} />
            </div>
          )}
          {change.isError && (
            <div role="alert" className="mt-2">
              <Problem
                text={`${t.failed} ${failureReason(change.error, language)}`}
                cause={change.error}
              />
            </div>
          )}
        </>
      }
    />
  );
}
