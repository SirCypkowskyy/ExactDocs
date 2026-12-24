import { useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";
import { MIN_PASSWORD_LENGTH } from "@/shared/config/identity";
import { common, useLanguage, useMessages } from "@/shared/lib/i18n";
import { Button } from "@/shared/ui/button";
import {
  DialogContent,
  DialogDescription,
  DialogRoot,
  DialogTitle,
  useDialogBusy,
} from "@/shared/ui/dialog";
import { Field } from "@/shared/ui/field";
import { FormAlert } from "@/shared/ui/form-alert";
import { SelectField } from "@/shared/ui/select-field";
import { standingErrors } from "@/shared/ui/states/standing-errors";
import { createUser } from "../api/users-query";
import { ROLES, usersKey } from "../constants";
import { messages } from "../messages";
import { explainUserError, type FieldErrors, type Role, validateNewUser } from "../model/user";

interface Props {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onCreated: (username: string) => void;
}

/** A new local account. The operator chooses its first password and passes it on. */
export function CreateUserDialog({ open, onOpenChange, onCreated }: Props) {
  return (
    <DialogRoot open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <Body onDone={() => onOpenChange(false)} onCreated={onCreated} />
      </DialogContent>
    </DialogRoot>
  );
}

const valuesOf = (form: HTMLFormElement) => {
  const data = new FormData(form);
  return {
    username: String(data.get("new-username") ?? "").trim(),
    password: String(data.get("new-password") ?? ""),
    confirm: String(data.get("new-confirm") ?? ""),
    role: String(data.get("new-role") ?? "user") as Role,
  };
};

function Body({ onDone, onCreated }: { onDone: () => void; onCreated: (name: string) => void }) {
  const queryClient = useQueryClient();
  const language = useLanguage();
  const { create: t, roles } = useMessages(messages);
  const c = useMessages(common);
  const [fields, setFields] = useState<FieldErrors>({});
  // The failure itself, so its words follow the language if it changes meanwhile.
  const [failure, setFailure] = useState<{ error: unknown }>();
  const [pending, setPending] = useState(false);
  useDialogBusy(pending);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (pending) return;
    const values = valuesOf(event.currentTarget);
    const found = validateNewUser(values, language);
    setFields(found);
    setFailure(undefined);
    const first = (["username", "password", "confirm"] as const).find((k) => found[k]);
    if (first) {
      document.getElementById(`new-${first}`)?.focus();
      return;
    }
    setPending(true);
    try {
      const created = await createUser({
        username: values.username,
        password: values.password,
        role: values.role,
      });
      onCreated(created.username);
      onDone();
    } catch (error) {
      setFailure({ error });
    } finally {
      setPending(false);
      void queryClient.invalidateQueries({ queryKey: usersKey });
    }
  }

  function correct(event: FormEvent<HTMLFormElement>) {
    const found = validateNewUser(valuesOf(event.currentTarget), language);
    setFields(standingErrors(fields, found, event));
  }

  return (
    <form onSubmit={submit} onInput={correct} noValidate>
      <DialogTitle>{t.title}</DialogTitle>
      <DialogDescription>{t.description}</DialogDescription>
      <div className="mt-5">
        <FormAlert
          id="new-user-alert"
          message={failure && explainUserError(failure.error, language)}
          cause={failure?.error}
        />
      </div>
      <div className="flex flex-col gap-4">
        <Field
          id="new-username"
          label={t.username}
          autoComplete="off"
          autoCapitalize="none"
          spellCheck={false}
          error={fields.username}
        />
        <Field
          id="new-password"
          label={t.password}
          type="password"
          autoComplete="new-password"
          hint={t.passwordHint(MIN_PASSWORD_LENGTH)}
          error={fields.password}
        />
        <Field
          id="new-confirm"
          label={t.repeat}
          type="password"
          autoComplete="new-password"
          error={fields.confirm}
        />
        <SelectField id="new-role" label={t.role} defaultValue="user" hint={t.roleHint}>
          {ROLES.map((role) => (
            <option key={role} value={role}>
              {roles[role]}
            </option>
          ))}
        </SelectField>
      </div>
      <div className="mt-6 flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
        <Button variant="ghost" aria-disabled={pending} onClick={() => !pending && onDone()}>
          {c.cancel}
        </Button>
        <Button type="submit" pending={pending}>
          {t.submit}
        </Button>
      </div>
    </form>
  );
}
