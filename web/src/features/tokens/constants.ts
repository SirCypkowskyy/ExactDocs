import { CircleX, Clock, Infinity as Endless } from "lucide-react";
import { DAY_MS } from "@/shared/config/time";
import type { TableConfig } from "@/shared/ui/data-table/table-search";

export const tokensKey = ["tokens"] as const;

/** The same marks as the expiry cell's pills. */
export const EXPIRY_ICONS = { expired: CircleX, soon: Clock, never: Endless } as const;

/** Which libraries a token reaches: all the account can, some, or none. */
export const TOKEN_SCOPES = ["all", "some", "none"] as const;

/** The expiry filter's choices. */
export const TOKEN_EXPIRIES = ["expired", "soon", "never"] as const;

/** The last-use filter's choices. */
export const TOKEN_USES = ["recent", "never"] as const;

/** An account holds at most this many tokens (backend: 409 `too_many_tokens`). */
export const MAX_TOKENS = 50;

/** The token table (DataTable v2, client mode): newest first, no page larger than the cap. */
export const TOKENS_TABLE: TableConfig = {
  id: "tokens",
  sortFields: ["name", "created", "expires", "used"],
  defaultSort: "-created",
  maxRows: MAX_TOKENS,
};

/** A token that expires within this is about to. */
export const SOON = 7 * DAY_MS;

/** A token used within this is in use. */
export const RECENT = 30 * DAY_MS;

/** The server refuses a longer name (`MAX_TOKEN_NAME_LENGTH`); openapi.json only caps raw input. */
export const MAX_NAME_LENGTH = 64;

/** The expiry choices, in the order the form offers them; their words are in the catalogue. */
export const EXPIRY_CHOICES = ["never", "7", "30", "90", "365"] as const;
