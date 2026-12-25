import { Pencil, Trash2 } from "lucide-react";
import { card } from "@/shared/config/recipes";
import { useMessages } from "@/shared/lib/i18n";
import { modeHelp } from "@/shared/lib/retrieval-modes";
import { cn } from "@/shared/lib/utils";
import { Badge } from "@/shared/ui/badge";
import { IconButton } from "@/shared/ui/button";
import type { ModeRule } from "../../api/modes";
import { messages } from "../../messages";
import { subjectName } from "./subject";

/** The rules in force; a stored one can be changed or removed, a configured one only read. */
export function RuleList({
  rules,
  onEdit,
  onRemove,
}: {
  rules: readonly ModeRule[];
  onEdit: (rule: ModeRule) => void;
  onRemove: (rule: ModeRule) => void;
}) {
  const t = useMessages(messages).modes;
  const names = useMessages(modeHelp);
  if (rules.length === 0) {
    return <p className={cn(card, "p-4 text-body text-muted-foreground")}>{t.none}</p>;
  }
  return (
    <ul aria-label={t.listLabel} className={cn(card, "divide-y divide-rule px-4")}>
      {rules.map((rule) => (
        <li key={`${rule.kind}:${rule.subject}`} className="flex items-center gap-3 py-2.5">
          <div className="min-w-0 flex-1">
            <p className="flex flex-wrap items-center gap-x-2 gap-y-1 text-body font-medium">
              <span className="text-muted-foreground">{t.kind[rule.kind]}</span>
              <span
                className={cn(
                  "[overflow-wrap:anywhere]",
                  rule.kind === "group" && "font-mono text-mono",
                )}
              >
                {subjectName(rule, t)}
              </span>
              {rule.configured && <Badge>{t.configured}</Badge>}
            </p>
            <p className="text-small text-muted-foreground">
              {rule.modes.map((mode) => names[mode].name).join(", ")}
            </p>
          </div>
          {!rule.configured && (
            <>
              <IconButton
                size="icon-sm"
                label={t.edit(subjectName(rule, t))}
                onClick={() => onEdit(rule)}
              >
                <Pencil aria-hidden="true" />
              </IconButton>
              <IconButton
                size="icon-sm"
                variant="destructive"
                label={t.remove(subjectName(rule, t))}
                onClick={() => onRemove(rule)}
              >
                <Trash2 aria-hidden="true" />
              </IconButton>
            </>
          )}
        </li>
      ))}
    </ul>
  );
}
