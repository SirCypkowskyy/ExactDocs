import { useEffect, useSyncExternalStore } from "react";
import { getJson, HttpError, sendJson } from "@/shared/lib/http";
import {
  adoptAccountPreferences,
  normalizePreferences,
  onPreferencesChange,
  type Preferences,
  readPreferences,
} from "@/shared/lib/preferences";
import { PREFERENCES_PATH, SAVE_DELAY_MS } from "../constants";

/*
 * Interface preferences follow the person (#487). Before sign-in they live in this browser; at
 * sign-in an account with nothing saved takes the browser's choices, an account with saved choices
 * wins; while signed in every change is saved (debounced, so a run of clicks is one request). When
 * the account can't be reached the choices still apply here, and the next change or Retry sends them.
 *
 * `leaderboard_opt_in` (#510) is consent, not a look: it is always the account's own. A browser's
 * copy may be someone else's (the person before on a shared computer), so at sign-in the account's
 * answer replaces it even when the account saved nothing else, and only then is it sent back. A
 * change to it that could not be saved is taken back, so the switch never claims more than the
 * account says.
 */

type AccountPreferences = { saved: boolean; preferences: Preferences };

interface Sync {
  /** Where the choices are kept now. */
  status: "browser" | "saving" | "saved" | "unavailable" | "error";
  /** The account's copy was read, so an account-only choice shows the account's answer. */
  known: boolean;
  /** The last change to the leaderboard opt-in was not saved and has been taken back. */
  optInReverted: boolean;
}

let sync: Sync = { status: "browser", known: false, optInReverted: false };
let retry: () => Promise<void> = async () => {};
const listeners = new Set<() => void>();
function setSync(patch: Partial<Sync>) {
  sync = { ...sync, ...patch };
  for (const listener of listeners) listener();
}

/** The choices made since `before`. */
const changedSince = (before: Preferences, now: Preferences): Partial<Preferences> =>
  Object.fromEntries(
    Object.entries(now).filter(([key, value]) => value !== before[key as keyof Preferences]),
  );

/** Mounted once in the signed-in shell. */
export function usePreferencesSync(signedIn: boolean) {
  useEffect(() => {
    setSync({ status: "browser", known: false, optInReverted: false });
    if (!signedIn) return;
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout> | undefined;
    let changes = 0;
    const before = readPreferences();
    let local = before;
    /** The account's own opt-in, once it was read. */
    let consent: boolean | undefined;

    /** Reads the account's copy and adopts it; tells whether this browser has something to add. */
    const load = async (): Promise<boolean> => {
      const remote = await getJson<AccountPreferences>(PREFERENCES_PATH);
      if (cancelled) return false;
      const theirs = normalizePreferences(remote.preferences);
      const mine = remote.saved ? changedSince(before, local) : local;
      consent = theirs.leaderboard_opt_in;
      adoptAccountPreferences({ ...theirs, ...mine, leaderboard_opt_in: consent });
      setSync({ known: true });
      return Object.keys(mine).some((key) => key !== "leaderboard_opt_in");
    };
    const send = async () => {
      const change = changes;
      try {
        if (consent !== undefined || (await load())) {
          const sent = local;
          await sendJson<AccountPreferences>("PUT", PREFERENCES_PATH, sent);
          consent = sent.leaderboard_opt_in;
        }
        if (!cancelled && change === changes) setSync({ status: "saved", optInReverted: false });
      } catch (error) {
        // A newer change is on its way: its own answer decides.
        if (cancelled || change !== changes) return;
        const optInReverted = consent !== undefined && local.leaderboard_opt_in !== consent;
        if (optInReverted)
          adoptAccountPreferences({ ...local, leaderboard_opt_in: consent === true });
        // A server without #487 answers 404: the choices simply stay in this browser.
        const missing = error instanceof HttpError && error.status === 404;
        setSync({ status: missing ? "unavailable" : "error", optInReverted });
      }
    };
    retry = send;
    const stop = onPreferencesChange((prefs, source) => {
      local = prefs;
      if (source !== "local" || sync.status === "unavailable") return;
      changes += 1;
      clearTimeout(timer);
      setSync({ status: "saving", optInReverted: false });
      timer = setTimeout(() => void send(), SAVE_DELAY_MS);
    });
    void send();
    return () => {
      cancelled = true;
      clearTimeout(timer);
      stop();
    };
  }, [signedIn]);
}

/** Tries the last save (or the first read) again. */
export const retryPreferencesSync = () => retry();

/** Where the choices are kept, and what is known of the account's own. */
export function usePreferencesSyncState(): Sync {
  return useSyncExternalStore(
    (listener) => {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
    () => sync,
    () => sync,
  );
}
