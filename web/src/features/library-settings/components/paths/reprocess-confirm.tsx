import { RefreshCw } from "lucide-react";
import { useLanguage } from "@/shared/lib/i18n";
import { ConfirmDialog } from "@/shared/ui/confirm-dialog";
import { reprocessWarning, type SettingsChange } from "../../model/selection";

interface ConfirmProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  change: SettingsChange;
  /** The newest re-processing failed: this one runs in full. */
  afterFailure: boolean;
  refs: readonly string[];
  pending: boolean;
  onConfirm: () => void;
  onCloseAutoFocus: (event: Event) => void;
}

/** The warning saving waits for: every version is re-processed. It cannot close mid-request. */
export function ReprocessConfirm({ change, afterFailure, refs, ...p }: ConfirmProps) {
  const language = useLanguage();
  const words = reprocessWarning(change, refs, afterFailure, language);
  return (
    <ConfirmDialog
      {...p}
      tone="default"
      icon={<RefreshCw aria-hidden="true" data-icon-motion="refresh" />}
      title={words.title}
      description={<span className="text-foreground [overflow-wrap:anywhere]">{words.what}</span>}
      confirmLabel={words.confirm}
    >
      <p className="mt-1.5">{words.safe}</p>
    </ConfirmDialog>
  );
}
