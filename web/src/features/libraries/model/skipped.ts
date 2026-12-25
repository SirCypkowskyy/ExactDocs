import type { components } from "@/shared/lib/api-schema";
import { currentLanguage, formatNumber, type Language } from "@/shared/lib/i18n";
import { SKIP_CODES } from "../constants";
import { addMessages } from "../messages/add";

/* The files an import skipped or noted, grouped by reason. */

type FileProblem = components["schemas"]["FileProblemSummary"];

type SkipReasons = (typeof addMessages)["en"]["skipReasons"];

const skipReason = (code: string, language: Language) =>
  SKIP_CODES.has(code) ? addMessages[language].skipReasons[code as keyof SkipReasons] : undefined;

interface SkipGroup {
  code: string;
  label: string;
  /** True when the code is one we have words for; otherwise each file shows the server's sentence. */
  known: boolean;
  files: FileProblem[];
}

export interface ProblemSummary {
  skipGroups: SkipGroup[];
  skipped: number;
  notes: FileProblem[];
  /** More files were skipped than the job lists. */
  truncated: boolean;
}

export function summarizeProblems(
  problems: readonly FileProblem[],
  language: Language = currentLanguage(),
): ProblemSummary {
  const groups = new Map<string, SkipGroup>();
  const notes: FileProblem[] = [];
  let truncated = false;
  for (const p of problems) {
    if (p.code === "truncated") {
      truncated = true;
    } else if (p.is_skip) {
      const label = skipReason(p.code, language);
      const group = groups.get(p.code) ?? {
        code: p.code,
        label: label ?? addMessages[language].skipReasons.other,
        known: Boolean(label),
        files: [],
      };
      group.files.push(p);
      groups.set(p.code, group);
    } else {
      notes.push(p);
    }
  }
  const skipGroups = [...groups.values()].sort((a, b) => b.files.length - a.files.length);
  return {
    skipGroups,
    skipped: skipGroups.reduce((n, g) => n + g.files.length, 0),
    notes,
    truncated,
  };
}

/** `1000` listed and a truncation marker: the real count is higher, so say "1000+". */
export const skippedLabel = (summary: ProblemSummary, language: Language = currentLanguage()) =>
  `${formatNumber(summary.skipped, language)}${summary.truncated ? "+" : ""}`;
