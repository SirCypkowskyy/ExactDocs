import { Plus, X } from "lucide-react";
import type { FormEvent, RefObject } from "react";
import { common, useMessages } from "@/shared/lib/i18n";
import { Button } from "@/shared/ui/button";
import { Input } from "@/shared/ui/input";
import { quiet } from "../../constants";
import { messages } from "../../messages";

interface AddTagFormProps {
  inputId: string;
  statusId: string;
  field: RefObject<HTMLInputElement | null>;
  text: string;
  invalid: boolean;
  busy: boolean;
  onText: (text: string) => void;
  onSubmit: (event: FormEvent) => void;
  onClose: () => void;
}

/** The field a new manual tag is typed in; Escape or Cancel closes it. */
export function AddTagForm({
  inputId,
  statusId,
  field,
  text,
  invalid,
  busy,
  onText,
  onSubmit,
  onClose,
}: AddTagFormProps) {
  const t = useMessages(messages).tags;
  const c = useMessages(common);
  const hintId = `${inputId}-hint`;
  return (
    <form
      onSubmit={onSubmit}
      onKeyDown={(e) => {
        if (e.key === "Escape") onClose();
      }}
      className="mt-2 flex max-w-md flex-wrap items-center gap-2"
    >
      <label htmlFor={inputId} className="sr-only">
        {t.newTag}
      </label>
      <Input
        ref={field}
        id={inputId}
        autoFocus
        value={text}
        onChange={(e) => onText(e.target.value)}
        placeholder="onboarding"
        autoComplete="off"
        spellCheck={false}
        aria-invalid={invalid || undefined}
        // The reason a value was refused is read with the field.
        aria-describedby={invalid ? `${statusId} ${hintId}` : hintId}
        className="h-11 min-w-0 flex-1 text-body lg:h-8"
      />
      <Button type="submit" size="sm" pending={busy}>
        <Plus aria-hidden="true" data-icon-motion="turn" />
        {t.add}
      </Button>
      <button type="button" onClick={onClose} className={quiet}>
        <X aria-hidden="true" data-icon-motion="turn" className="size-3.5" />
        {c.cancel}
      </button>
      <p id={hintId} className="w-full text-small text-muted-foreground">
        {t.hint}
      </p>
    </form>
  );
}
