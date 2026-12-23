import { useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { signOut } from "../api/session-query";

/** Ends the session, then `onSignedOut`. `failed` stays until the next try. */
export function useSignOut(onSignedOut: () => void) {
  const queryClient = useQueryClient();
  const [pending, setPending] = useState(false);
  const [failed, setFailed] = useState(false);
  async function run() {
    if (pending) return;
    setPending(true);
    setFailed(false);
    try {
      await signOut(queryClient);
      onSignedOut();
    } catch {
      setFailed(true);
    } finally {
      setPending(false);
    }
  }
  return { pending, failed, run };
}
