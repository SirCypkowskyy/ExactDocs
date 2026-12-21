/** A sort the API takes: one of a list's fields, with `-` in front for descending. */
type SortOf<Field extends string> = Field | `-${Field}`;

const isSort = <Field extends string>(
  value: string,
  fields: readonly Field[],
): value is SortOf<Field> => {
  const known: readonly string[] = fields;
  return known.includes(value.replace(/^-/, ""));
};

/** A `sort` value from the URL (a field, `-` in front for descending), kept only when the API knows the field. */
export function pickSort<Field extends string>(
  value: unknown,
  fields: readonly Field[],
): SortOf<Field> | undefined {
  return typeof value === "string" && isSort(value, fields) ? value : undefined;
}

/** Free text from the URL, trimmed and capped at what the API accepts. */
export const textParam = (value: unknown): string | undefined =>
  (typeof value === "string" ? value.trim().slice(0, 256) : "") || undefined;
