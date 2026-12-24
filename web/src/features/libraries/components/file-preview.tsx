import { Eye, Info } from "lucide-react";
import { useState } from "react";
import { useLanguage, useMessages } from "@/shared/lib/i18n";
import { lines } from "@/shared/lib/path-selection";
import { Button } from "@/shared/ui/button";
import { FormAlert } from "@/shared/ui/form-alert";
import { type PreviewForm, usePreview } from "../hooks/use-preview";
import { addMessages } from "../messages/add";
import type { AddProblem, Context7, RepositoryPreview } from "../model/add-library";
import { shortSha } from "../model/library";
import { type PreviewFolder, previewCountText, previewKey } from "../model/preview";
import { Entries } from "./preview/file-tree";
import { OlderVersions } from "./preview/older-versions";

/** What the repository's `context7.json` said, or why it was ignored. All of it is untrusted text. */
function Context7Note({
  context7,
  warning,
  prefilled,
}: {
  context7: Context7 | null | undefined;
  warning: string | null | undefined;
  prefilled: boolean;
}) {
  const t = useMessages(addMessages).preview.context7;
  if (!context7 && !warning) return null;
  return (
    <div className="mt-4 rounded-md bg-accent px-3 py-2.5 text-body">
      <p className="inline-flex items-start gap-2 font-medium">
        <Info aria-hidden="true" className="mt-0.5 size-4 shrink-0 text-route" />
        {context7 ? t.found : t.ignored}
      </p>
      <div className="mt-1 space-y-1 pl-6 text-muted-foreground [overflow-wrap:anywhere]">
        {warning && <p>{warning}</p>}
        {context7?.project_title && (
          <p>
            {t.title} <span className="text-foreground">{context7.project_title}</span>
          </p>
        )}
        {context7?.description && (
          <p>
            {t.description} <span className="text-foreground">{context7.description}</span>
          </p>
        )}
        {prefilled && <p>{t.prefilled}</p>}
        {context7 && context7.rules.length > 0 && <p>{t.rules(context7.rules.length)}</p>}
        {context7?.notes?.map((note) => (
          <p key={note}>{note}</p>
        ))}
      </div>
    </div>
  );
}

interface Props {
  preview: RepositoryPreview;
  tree: PreviewFolder;
  /** The form changed since: the files may differ now. */
  stale: boolean;
  /** The include and exclude boxes were filled from `context7.json`. */
  prefilled: boolean;
  selected: ReadonlySet<string>;
  onSelect: (tag: string, on: boolean) => void;
  /** The ref the form will add now. */
  current: string | null;
  /** Inside another page's section (library settings): a sub-heading, and only the files. */
  compact?: boolean;
}

/** The files an import would take, as a tree with counts, and what `context7.json` adds. */
function FilePreview({
  preview,
  tree,
  stale,
  prefilled,
  selected,
  onSelect,
  current,
  compact = false,
}: Props) {
  const language = useLanguage();
  const t = addMessages[language].preview;
  const Heading = compact ? "h3" : "h2";
  return (
    <section
      aria-labelledby="preview-title"
      className="fade-in rounded-lg border border-border bg-raised px-4 py-4"
    >
      <Heading id="preview-title" className="text-section font-semibold">
        {compact ? t.filesTaken : t.filesToImport}
      </Heading>
      <p className="mt-0.5 text-body text-muted-foreground">
        <span className="font-mono text-mono [overflow-wrap:anywhere]">{preview.ref}</span>
        <span aria-hidden="true"> · </span>
        <span className="font-mono text-mono">{shortSha(preview.commit_sha)}</span>
        <span className="sr-only">{t.commit}</span>
      </p>
      <p className="mt-3 text-body font-medium">{previewCountText(preview, language)}</p>
      {stale && <p className="mt-1 text-body text-muted-foreground">{t.stale}</p>}
      {preview.total > 0 && (
        // Up to 1000 paths: the list scrolls on its own, and takes focus so every browser can scroll it.
        <section
          // biome-ignore lint/a11y/noNoninteractiveTabindex: a scrolling list must be reachable by keyboard (Safari does not focus scrollers)
          tabIndex={0}
          aria-label={t.matchingFiles}
          className={`mt-3 max-h-80 overflow-y-auto rounded-md bg-code px-3 py-2.5 font-mono text-mono outline-none focus-visible:ring-2 focus-visible:ring-ring ${stale ? "opacity-60" : ""}`}
        >
          <Entries folder={tree} root />
        </section>
      )}
      {!compact && (
        <>
          <Context7Note
            context7={preview.context7}
            warning={preview.context7_warning}
            prefilled={prefilled}
          />
          <OlderVersions
            versions={preview.context7?.previous_versions ?? []}
            current={current}
            selected={selected}
            onSelect={onSelect}
          />
        </>
      )}
    </section>
  );
}

function PreviewButton({ pending, onClick }: { pending: boolean; onClick: () => void }) {
  const t = useMessages(addMessages).preview;
  return (
    <Button
      variant="outline"
      pending={pending}
      aria-describedby="preview-hint"
      onClick={onClick}
      className="w-fit"
    >
      <Eye aria-hidden="true" data-icon-motion="pop" />
      {t.button}
    </Button>
  );
}

/** The Preview button and, once asked, the files the form as it stands would import. */
export function PreviewPanel({
  preview,
  form,
}: {
  preview: ReturnType<typeof usePreview>;
  form: PreviewForm;
}) {
  const language = useLanguage();
  const t = addMessages[language].preview;
  const shown = preview.preview;
  return (
    <>
      <div className="flex flex-col gap-1">
        <PreviewButton pending={preview.pending} onClick={() => void preview.start(form)} />
        <p id="preview-hint" className="text-body text-muted-foreground">
          {t.hint}
        </p>
      </div>
      <p role="status" className="sr-only">
        {shown && !preview.pending ? previewCountText(shown.result, language) : ""}
      </p>
      {shown && preview.tree && (
        <FilePreview
          preview={shown.result}
          tree={preview.tree}
          stale={shown.key !== previewKey(form)}
          prefilled={shown.prefilled}
          selected={preview.selected}
          onSelect={preview.select}
          current={form.ref}
        />
      )}
    </>
  );
}

interface SelectionPreviewProps {
  /** The library's repository. */
  url: string;
  /** The version to look at (the default one); null: the default branch. */
  version: string | null;
  include: string;
  exclude: string;
}

/**
 * The Preview button and its files for a library that exists already (its settings page): which
 * files the paths as typed take in one version, before they are saved. No paths means every
 * Markdown file there, so `**` is sent: an empty selection would take the repository's
 * context7.json paths instead, which a stored library no longer follows.
 */
export function SelectionPreview({ url, version, include, exclude }: SelectionPreviewProps) {
  const language = useLanguage();
  const t = addMessages[language].preview;
  const [problem, setProblem] = useState<AddProblem>();
  const preview = usePreview({
    onFail: setProblem,
    onPrefill: () => undefined,
    onStart: () => setProblem(undefined),
  });
  const empty = lines(include).length + lines(exclude).length === 0;
  const form: PreviewForm = { url, ref: version, include: empty ? "**" : include, exclude };
  const shown = preview.preview;
  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-col gap-1">
        <PreviewButton pending={preview.pending} onClick={() => void preview.start(form)} />
        <p id="preview-hint" className="text-body text-muted-foreground">
          {t.selectionHint(version ? <span className="font-mono text-mono">{version}</span> : null)}
        </p>
      </div>
      <FormAlert id="preview-alert" {...problem} />
      <p role="status" className="sr-only">
        {shown && !preview.pending ? previewCountText(shown.result, language) : ""}
      </p>
      {shown && preview.tree && (
        <FilePreview
          preview={shown.result}
          tree={preview.tree}
          // `form` has `**` in place of empty boxes, as it was sent: clearing the boxes after an
          // empty-box preview keeps it current, because it asked for exactly that.
          stale={shown.key !== previewKey(form)}
          prefilled={false}
          selected={preview.selected}
          onSelect={preview.select}
          current={version}
          compact
        />
      )}
    </div>
  );
}
