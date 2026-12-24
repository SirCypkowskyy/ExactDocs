import { useMessages } from "@/shared/lib/i18n";
import type { TagRuleDraft } from "@/shared/lib/path-selection";
import { type RefChoice, refToSend } from "@/shared/lib/refs";
import type { useFocusAfterRender } from "@/shared/lib/use-focus-after-render";
import { Field } from "@/shared/ui/field";
import { RefPicker } from "@/shared/ui/ref-picker";
import type { usePreview } from "../../hooks/use-preview";
import type { Checked } from "../../hooks/use-private-access";
import { addMessages } from "../../messages/add";
import type { AddField } from "../../model/add-library";
import { PreviewPanel } from "../file-preview";
import { AdvancedOptions } from "../file-selection";

function LibraryIdField({
  value,
  error,
  onChange,
}: {
  value: string;
  error: string | undefined;
  onChange: (value: string) => void;
}) {
  const t = useMessages(addMessages).libraryId;
  return (
    <Field
      id="library-id"
      label={t.label}
      autoComplete="off"
      spellCheck={false}
      value={value}
      error={error}
      hint={t.hint}
      className="font-mono"
      onChange={(e) => onChange(e.target.value)}
    />
  );
}

type FieldState<T> = readonly [T, (value: T) => void];

/**
 * What the form asks once the repository answered: the library ID, the version, the advanced
 * paths and tag rules, and the preview. Editing a field clears its error.
 */
export function CheckedFields({
  checked,
  errors,
  clear,
  focusAfterRender,
  preview,
  libraryId: [libraryId, setLibraryId],
  choice: [choice, setChoice],
  typedRef: [typedRef, setTypedRef],
  onUnavailable,
  advanced: [advanced, setAdvanced],
  include: [include, setInclude],
  exclude: [exclude, setExclude],
  rules: [rules, setRules],
  showRuleErrors,
}: {
  checked: Checked;
  errors: { [K in AddField]?: string | undefined };
  clear: (field: AddField) => void;
  focusAfterRender: ReturnType<typeof useFocusAfterRender>;
  preview: ReturnType<typeof usePreview>;
  libraryId: FieldState<string>;
  choice: FieldState<RefChoice>;
  typedRef: FieldState<string>;
  onUnavailable: () => void;
  advanced: FieldState<boolean>;
  include: FieldState<string>;
  exclude: FieldState<string>;
  rules: FieldState<TagRuleDraft[]>;
  showRuleErrors: boolean;
}) {
  return (
    <div className="fade-in flex flex-col gap-6">
      <LibraryIdField
        value={libraryId}
        error={errors.id}
        onChange={(v) => {
          setLibraryId(v);
          clear("id");
        }}
      />
      <RefPicker
        url={checked.url}
        credential={checked.credential}
        choice={choice}
        typed={typedRef}
        error={errors.ref}
        onChoice={(c) => {
          setChoice(c);
          clear("ref");
          // A new field appears for a typed ref: the user's next move is to type.
          if (c.kind === "other") {
            focusAfterRender(() => document.getElementById("ref-typed"));
          }
        }}
        onUnavailable={onUnavailable}
        onTyped={(v) => {
          setTypedRef(v);
          clear("ref");
        }}
      />
      <AdvancedOptions
        open={advanced}
        onOpen={setAdvanced}
        include={include}
        exclude={exclude}
        rules={rules}
        pathError={errors.paths}
        tagError={errors.tags}
        showRuleErrors={showRuleErrors}
        onInclude={(v) => {
          setInclude(v);
          clear("paths");
        }}
        onExclude={(v) => {
          setExclude(v);
          clear("paths");
        }}
        onRules={(r) => {
          setRules(r);
          clear("tags");
        }}
      />
      <PreviewPanel
        preview={preview}
        form={{
          url: checked.url,
          ref: refToSend(choice, typedRef),
          include,
          exclude,
          credential: checked.credential,
        }}
      />
    </div>
  );
}
