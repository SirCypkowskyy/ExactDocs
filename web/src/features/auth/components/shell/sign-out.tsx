import { useRouter } from "@tanstack/react-router";
import { useMessages } from "@/shared/lib/i18n";
import { FieldError } from "@/shared/ui/states/field-error";
import { useSignOut } from "../../hooks/use-sign-out";
import { messages } from "../../messages";

/* Signing out from a menu of the shell. */

export function useShellSignOut() {
  const router = useRouter();
  return useSignOut(() => void router.navigate({ to: "/sign-in", replace: true }));
}

/** Under a menu's Sign out, which stays open for it. */
export function SignOutFailed({ failed }: { failed: boolean }) {
  const t = useMessages(messages).signOut;
  return (
    <div role="alert">
      {failed && (
        <FieldError id="shell-sign-out-error" className="px-2 py-1.5">
          {t.failed}
        </FieldError>
      )}
    </div>
  );
}
