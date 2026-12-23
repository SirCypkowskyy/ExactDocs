import { useMutation, useQueryClient } from "@tanstack/react-query";
import { CircleCheck, Info, KeyRound } from "lucide-react";
import { type FormEvent, useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import { MAX_PASSWORD_LENGTH, MIN_PASSWORD_LENGTH } from "@/shared/config/identity";
import { useLanguage, useMessages } from "@/shared/lib/i18n";
import { Button } from "@/shared/ui/button";
import { FormAlert } from "@/shared/ui/form-alert";
import { Section } from "@/shared/ui/page";
import { standingErrors } from "@/shared/ui/states/standing-errors";
import { changePassword, sessionQueryOptions } from "../api/session-query";
import { HIDDEN_PASSWORDS, PASSWORD_ALERT_ID, PASSWORD_FIELDS } from "../constants";
import { useSession } from "../hooks/use-session";
import { messages } from "../messages";
import {
  explainPasswordError,
  type PasswordErrors,
  type PasswordField,
  signInMethodNote,
  validatePasswordChange,
  withoutPassword,
} from "../model/password";
import { focusField } from "./focus-field";
import { LinkedProviders } from "./linked-providers";
import { PasswordInput } from "./password-input";

/*
 * Account → Sign-in (#505, #506, blocks-map §3): how this person signs in, one Section per
 * subject: the password, then the linked sign-in providers.
 */

const inputId = (field: PasswordField) => `password-${field}`;

const valuesOf = (form: HTMLFormElement) => {
  const data = new FormData(form);
  return {
    current: String(data.get(inputId("current")) ?? ""),
    next: String(data.get(inputId("next")) ?? ""),
    confirm: String(data.get(inputId("confirm")) ?? ""),
  };
};

export function SignInSettings({
  linked,
  linkError,
  onLinkResultSeen,
}: {
  /** `?linked=<provider>` after a link finished (#506). */
  linked?: string | undefined;
  /** `?link_error=<code>` after a link was refused. */
  linkError?: string | undefined;
  /** Drops both from the URL once they were shown. */
  onLinkResultSeen?: (() => void) | undefined;
} = {}) {
  return (
    <div className="flex flex-col gap-12">
      <PasswordSection />
      <LinkedProviders linked={linked} linkError={linkError} onLinkResultSeen={onLinkResultSeen} />
    </div>
  );
}

function PasswordSection() {
  const session = useSession();
  const t = useMessages(messages).password;
  // The server refused a change because the account has no password (409): the note that
  // replaces the form takes focus, so the person is not left on a button that is gone.
  const [refused, setRefused] = useState(false);
  if (!session?.account) return null;
  return (
    <Section
      id="password"
      title={t.title}
      icon={<KeyRound />}
      description={session.account.has_password ? t.description : undefined}
    >
      {session.account.has_password ? (
        <PasswordForm onExternal={() => setRefused(true)} />
      ) : (
        <NoPasswordNote text={signInMethodNote(session)} focus={refused} />
      )}
    </Section>
  );
}

function NoPasswordNote({ text, focus }: { text: string; focus: boolean }) {
  const note = useRef<HTMLParagraphElement>(null);
  useEffect(() => {
    if (focus) note.current?.focus();
  }, [focus]);
  return (
    <p
      ref={note}
      tabIndex={-1}
      className="flex max-w-prose items-start gap-2 rounded-md bg-secondary px-3 py-2.5 text-body outline-none focus-visible:ring-2 focus-visible:ring-ring"
    >
      <Info aria-hidden="true" className="mt-0.5 size-4 shrink-0 text-muted-foreground" />
      <span>{text}</span>
    </p>
  );
}

function PasswordForm({ onExternal }: { onExternal: () => void }) {
  const t = useMessages(messages).password;
  const language = useLanguage();
  const queryClient = useQueryClient();
  const form = useRef<HTMLFormElement>(null);
  const [invalid, setInvalid] = useState<PasswordErrors>({});
  // The failure itself, so its words follow the language if it changes meanwhile.
  const [failure, setFailure] = useState<{ error: unknown }>();
  const [shown, setShown] = useState(HIDDEN_PASSWORDS);
  const [changed, setChanged] = useState(false);
  const change = useMutation({
    mutationFn: changePassword,
    // Success changes nothing cached: this session stays, and so do the tokens. A 409 says the
    // account has no password after all, so the cached session learns that and the form goes.
    onError: (error) => {
      if (explainPasswordError(error).external) {
        queryClient.setQueryData(sessionQueryOptions().queryKey, withoutPassword);
      }
    },
  });

  const problem = failure ? explainPasswordError(failure.error, language) : {};

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (change.isPending) return;
    const values = valuesOf(event.currentTarget);
    const found = validatePasswordChange(values, language);
    setInvalid(found);
    setFailure(undefined);
    setChanged(false);
    const first = PASSWORD_FIELDS.find((k) => found[k]);
    if (first) return focusField(inputId(first));

    change.mutate(
      { current_password: values.current, new_password: values.next },
      {
        onSuccess: () => {
          form.current?.reset();
          setShown(HIDDEN_PASSWORDS);
          setChanged(true);
          toast.success(t.toast, {
            description: t.toastHint,
            icon: <CircleCheck aria-hidden="true" data-icon-motion="draw" className="size-4" />,
          });
        },
        onError: (error) => {
          const explained = explainPasswordError(error, language);
          if (explained.external) return onExternal();
          setFailure({ error });
          setInvalid(explained.fields ?? {});
          const wrong = PASSWORD_FIELDS.find((k) => explained.fields?.[k]);
          if (wrong) focusField(inputId(wrong), { select: true });
        },
      },
    );
  }

  function correct(event: FormEvent<HTMLFormElement>) {
    const found = validatePasswordChange(valuesOf(event.currentTarget), language);
    setInvalid(standingErrors(invalid, found, event));
  }

  const box = (field: PasswordField) => ({
    id: inputId(field),
    label: t[field],
    showLabel: t.show[field],
    hideLabel: t.hide[field],
    error: invalid[field],
    shown: shown[field],
    onShownChange: (next: boolean) => setShown((s) => ({ ...s, [field]: next })),
  });

  return (
    <form ref={form} onSubmit={submit} onInput={correct} noValidate className="max-w-md">
      <FormAlert id={PASSWORD_ALERT_ID} message={problem.message} link={problem.link} />
      <div className="flex flex-col gap-5">
        <PasswordInput {...box("current")} autoComplete="current-password" />
        <PasswordInput
          {...box("next")}
          autoComplete="new-password"
          hint={t.hint(MIN_PASSWORD_LENGTH, MAX_PASSWORD_LENGTH)}
        />
        <PasswordInput {...box("confirm")} autoComplete="new-password" />
        <div className="flex flex-col items-start gap-3">
          <Button type="submit" pending={change.isPending}>
            <KeyRound aria-hidden="true" data-icon-motion="tilt" />
            {t.submit}
          </Button>
          <p role="status" className="text-body text-muted-foreground">
            {changed && (
              <span className="fade-in inline-flex items-start gap-2">
                <CircleCheck
                  aria-hidden="true"
                  data-icon-motion="draw"
                  className="mt-0.5 size-4 shrink-0 text-positive"
                />
                {t.changed}
              </span>
            )}
          </p>
        </div>
      </div>
    </form>
  );
}
