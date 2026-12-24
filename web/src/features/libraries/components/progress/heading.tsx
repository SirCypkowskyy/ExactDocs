import { Fragment } from "react";
import { cn } from "@/shared/lib/utils";
import { LibraryMark } from "@/shared/ui/library-mark";

/** `/acme/payments`, breaking after each slash on a narrow screen instead of mid-word. */
function LibraryId({ id }: { id: string }) {
  return id
    .split("/")
    .slice(1)
    .map((part) => (
      <Fragment key={part}>
        /<wbr />
        {part}
      </Fragment>
    ));
}

/** A new library names the library; a version added to one names the version (we are on the library already). */
export function Heading({
  ref,
  version,
  verb,
  refName,
  libraryId,
}: {
  ref: React.Ref<HTMLHeadingElement>;
  version: boolean;
  verb: string;
  refName: string;
  libraryId: string;
}) {
  const Tag = version ? "h3" : "h2";
  return (
    <Tag
      id="progress-title"
      ref={ref}
      tabIndex={-1}
      className={cn(
        "font-semibold outline-none",
        version ? "text-section" : "flex items-start gap-3 text-title tracking-[-0.01em]",
      )}
    >
      {/* A new library is named with its mark (DESIGN.md): the generic one, as its import is what
          looks for a logo (the add answer has none to show). */}
      {!version && <LibraryMark id={libraryId} size="lg" className="mt-0.5" />}
      <span className="min-w-0">
        {verb}{" "}
        <span className="font-mono font-normal [overflow-wrap:anywhere]">
          {version ? refName : <LibraryId id={libraryId} />}
        </span>
      </span>
    </Tag>
  );
}
