import type { KeyboardEvent, ReactNode } from "react";

/**
 * Boxes with a button of their own that may sit inside another form, where HTML allows no second
 * `<form>`: Enter in a box sends these, never the form around them.
 */
export function FieldsForm({
  label,
  onSubmit,
  children,
}: {
  label: string;
  onSubmit: () => void;
  children: ReactNode;
}) {
  function onKeyDown(event: KeyboardEvent) {
    const box = event.target instanceof HTMLInputElement && event.target.type !== "file";
    if (event.key !== "Enter" || !box || event.nativeEvent.isComposing) return;
    event.preventDefault();
    onSubmit();
  }
  return (
    <fieldset
      aria-label={label}
      onKeyDown={onKeyDown}
      className="flex min-w-0 max-w-xl flex-col gap-4"
    >
      {children}
    </fieldset>
  );
}
