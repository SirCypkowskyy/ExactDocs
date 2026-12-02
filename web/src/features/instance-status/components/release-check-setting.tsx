import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useMessages } from "@/shared/lib/i18n";
import { PreferenceToggle } from "@/shared/ui/interface-settings";
import { releaseCheckQueryOptions, setReleaseCheck } from "../api/instance-status";
import { messages } from "../messages";

/*
 * Overview → the release check's switch (#736), for operators. Off until switched on; when the
 * server's configuration sets `update_check`, the switch shows it and cannot change it.
 */
export function ReleaseCheckSetting() {
  const t = useMessages(messages).releaseCheck;
  const queryClient = useQueryClient();
  const check = useQuery(releaseCheckQueryOptions());
  const change = useMutation({
    mutationFn: setReleaseCheck,
    onSuccess: (data) => queryClient.setQueryData(releaseCheckQueryOptions().queryKey, data),
  });
  const data = check.data;
  return (
    <PreferenceToggle
      label={t.label}
      checked={data?.enabled ?? false}
      disabled={!data || data.configured || change.isPending}
      onChange={(enabled) => change.mutate(enabled)}
      description={
        <>
          <p>{t.description}</p>
          {data?.configured && <p className="mt-2">{t.configured}</p>}
          {change.isError && (
            <p role="alert" className="mt-2">
              {t.failed}
            </p>
          )}
        </>
      }
    />
  );
}
