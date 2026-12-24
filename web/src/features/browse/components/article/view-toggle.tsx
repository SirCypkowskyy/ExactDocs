import { Code, Eye } from "lucide-react";
import { useMessages } from "@/shared/lib/i18n";
import { viewToggle } from "../../constants";
import { messages } from "../../messages";

export type View = "rendered" | "source";

/** Rendered text or the file as stored: the source is always one click away. */
export function ViewToggle({ view, onChange }: { view: View; onChange: (view: View) => void }) {
  const t = useMessages(messages).article;
  return (
    <fieldset className="m-0 inline-flex min-w-0 rounded-md border-0 bg-secondary p-0.5">
      <legend className="sr-only">{t.view}</legend>
      {(["rendered", "source"] as const).map((v) => (
        <button
          key={v}
          type="button"
          aria-pressed={view === v}
          onClick={() => onChange(v)}
          className={`${viewToggle} cursor-pointer ${
            view === v
              ? "bg-background text-foreground shadow-xs ring-1 ring-border"
              : "text-muted-foreground can-hover:hover:text-foreground"
          }`}
        >
          {v === "rendered" ? (
            <Eye aria-hidden="true" data-icon-motion="pop" className="size-4" />
          ) : (
            <Code aria-hidden="true" data-icon-motion="pop" className="size-4" />
          )}
          {t[v]}
        </button>
      ))}
    </fieldset>
  );
}
