/* The IDs of a provider's row: focus lands on its action, and an inert one points at its reason. */

export const actionId = (name: string) => `provider-${name}-action`;

export const reasonId = (name: string) => `provider-${name}-reason`;
