import type { FormEvent } from "react";

type Errors<K extends string> = Partial<Record<K, string>>;

/**
 * The shown field errors that still stand after a form's `input` event; it never adds one, so
 * nobody is corrected while typing. An error stays while the checks still find it (`found`, on the
 * values as typed). A server's refusal, which no check finds, stays until its own field changes.
 * The input's name ends in its field's name (`new-username`); `confirm` depends on the password too.
 */
export function standingErrors<K extends string>(
  shown: Errors<K>,
  found: Errors<K>,
  event: FormEvent<HTMLFormElement>,
): Errors<K> {
  const { name } = event.target as HTMLInputElement;
  const errors = Object.entries(shown) as [K, string][];
  const standing = errors.filter(
    ([field, error]) => found[field] === error || !(name.endsWith(field) || field === "confirm"),
  );
  return standing.length === errors.length
    ? shown
    : (Object.fromEntries(standing) as unknown as Errors<K>);
}
