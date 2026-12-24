import { useLanguage, useMessages } from "@/shared/lib/i18n";
import { ruleText } from "@/shared/lib/role-rules";
import { Chips } from "@/shared/ui/data-table/cells";
import { type RoleRuleList, rulesOf } from "../model/role-rule";
import type { User } from "../model/user";
import { rulesMessages } from "../rules-messages";

/** The rules an account matches: in words, or only how many until the rules list has loaded. */
export function RulesCell({ user, rules }: { user: User; rules: RoleRuleList | undefined }) {
  const language = useLanguage();
  const t = useMessages(rulesMessages);
  const ids = user.rules ?? [];
  if (!rules && ids.length > 0) {
    return (
      <span className="num whitespace-nowrap text-muted-foreground">
        {t.page.count(ids.length)}
      </span>
    );
  }
  return (
    <Chips
      items={rulesOf(ids, rules).map((r) => ruleText(r, language))}
      more={(n) => t.origin.more(n, user.username)}
      title={t.origin.all(user.username)}
      look="pill"
    />
  );
}
