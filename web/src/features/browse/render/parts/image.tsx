import { ImageOff } from "lucide-react";
import { useState } from "react";
import { useMessages } from "@/shared/lib/i18n";
import { messages } from "../../messages";

function NoImage({ alt }: { alt: string }) {
  const t = useMessages(messages).render;
  return (
    <span className="doc-noimage">
      <ImageOff aria-hidden="true" className="size-4 shrink-0" />
      <span>{t.noImage(alt)}</span>
    </span>
  );
}

/** An image that tries each source in turn, then shows its alt text. Size is not known: CSS bounds it. */
export function Img({ sources, alt }: { sources: readonly string[]; alt: string }) {
  // `failed` counts the sources that errored. The caller keys this by `sources`, so a changed list
  // (a late access answer adding the host fallback) starts again at the first.
  const [failed, setFailed] = useState(0);
  const src = sources[failed];
  if (!src) return <NoImage alt={alt} />;
  return (
    <img
      src={src}
      alt={alt}
      loading="lazy"
      decoding="async"
      referrerPolicy="no-referrer"
      onError={() => setFailed((n) => n + 1)}
    />
  );
}
