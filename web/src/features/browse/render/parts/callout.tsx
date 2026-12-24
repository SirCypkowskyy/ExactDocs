import type { ReactNode } from "react";
import { useMessages } from "@/shared/lib/i18n";
import { messages } from "../../messages";
import { CALLOUT_ICONS } from "../constants/markdown";
import { type Variant, variantOf } from "../parse";

/** A callout without a title shows its kind as the file wrote it: that is the document's word. */
const titled = (kind: string) => kind.charAt(0).toUpperCase() + kind.slice(1);

export function Callout({
  kind,
  title,
  children,
  collapsible,
  open,
}: {
  kind: string;
  title?: string | undefined;
  children: ReactNode;
  collapsible?: boolean;
  open?: boolean;
}) {
  const t = useMessages(messages).render;
  const variant: Variant = variantOf(kind);
  const Icon = CALLOUT_ICONS[variant];
  const head = (
    <>
      <Icon aria-hidden="true" className="size-4 shrink-0" />
      <span>
        {/* A title replaces the type's name: screen readers still hear which kind of note it is. */}
        {title ? <span className="sr-only">{t.variant[variant]}: </span> : null}
        {title || titled(kind)}
      </span>
    </>
  );
  return collapsible ? (
    <details className={`doc-callout doc-${variant}`} open={open}>
      <summary>{head}</summary>
      <div className="doc-callout-body">{children}</div>
    </details>
  ) : (
    <div role="note" className={`doc-callout doc-${variant}`}>
      <p className="doc-callout-title">{head}</p>
      <div className="doc-callout-body">{children}</div>
    </div>
  );
}
