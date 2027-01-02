import { useState } from "react";
import type { SecretKind } from "@/shared/lib/credentials";
import { useFocusAfterRender } from "@/shared/lib/use-focus-after-render";
import type { Problem } from "../model/settings";

/** The field a ref error belongs to: the typed ref when it is shown, else the picker. */
export const refField = () =>
  document.getElementById("ref-typed") ?? document.getElementById("ref");

const credentialField = () => document.getElementById("version-credential");

/** What was refused, and where the form says so. */
export function useRefusals(
  kind: SecretKind | undefined,
  { byApp, isPrivate }: { byApp: boolean; isPrivate: boolean | undefined },
) {
  const focusAfterRender = useFocusAfterRender();
  const [fieldError, setFieldError] = useState<Problem>();
  const [credentialError, setCredentialError] = useState<Problem>();
  const [problem, setProblem] = useState<Problem>();
  const [askCredential, setAskCredential] = useState(false);
  const showCredential = Boolean(kind && ((isPrivate && !byApp) || askCredential));
  // A library stays with the app, also once that was refused, until someone asks for the box.
  const withApp = byApp && !showCredential;

  function takeSecret() {
    setAskCredential(true);
    setCredentialError(undefined);
    focusAfterRender(credentialField);
  }

  function refuse(p: Problem) {
    if (!p.field) {
      setProblem(p);
      return;
    }
    setProblem(undefined);
    const secret = p.field === "credential";
    setFieldError(secret ? undefined : p);
    setCredentialError(secret ? p : undefined);
    setAskCredential((was) => was || (secret && !withApp));
    // In the commit that shows the error, never a frame later.
    focusAfterRender(secret && !withApp ? credentialField : refField);
  }

  return {
    showCredential,
    withApp,
    problem,
    setProblem,
    fieldError,
    setFieldError,
    credentialError,
    setCredentialError,
    takeSecret,
    refuse,
  };
}
