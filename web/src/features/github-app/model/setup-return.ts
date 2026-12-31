/** What GitHub sends the browser back with after it created an app. Both work once. */
export interface SetupReturn {
  code: string;
  state: string;
}

const text = (value: unknown) =>
  typeof value === "string" || typeof value === "number" ? String(value) : undefined;

/** The address's `code` and `state`; anything else in it is dropped. */
export function parseSetupReturn(search: Record<string, unknown>): Partial<SetupReturn> {
  const code = text(search.code);
  const state = text(search.state);
  return { ...(code && { code }), ...(state && { state }) };
}
