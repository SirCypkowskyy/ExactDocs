import { type FormEvent, useState } from "react";
import { HttpError } from "@/shared/lib/http";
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
import { standingErrors } from "@/shared/ui/states/standing-errors";
import { transferLibrary } from "../api/grants";
import { messages } from "../messages";
import { explainSharingError } from "../model/grant";

interface Props {
  owner: string;
  repo: string;
  libraryId: string;
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onTransferred: (username: string) => void;
}

/** Hand the library over to another user. Only its creator (or an operator) sees this. */
export function TransferDialog({ open, onOpenChange, ...props }: Props) {
  return (
    <DialogRoot open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <Body {...props} onDone={() => onOpenChange(false)} />
      </DialogContent>
    </DialogRoot>
  );
}

function Body({
  owner,
  repo,
  libraryId,
  onTransferred,
  onDone,
}: Omit<Props, "open" | "onOpenChange"> & { onDone: () => void }) {
  const t = useMessages(messages);
  const c = useMessages(common);
  const language = useLanguage();
  const [errors, setErrors] = useState<{ username?: string }>({});
  const [problem, setProblem] = useState<{ message: string; cause: unknown }>();
  const [pending, setPending] = useState(false);
  useDialogBusy(pending);

  const check = (form: HTMLFormElement) => {
    const username = String(new FormData(form).get("transfer-username") ?? "").trim();
    return { username, found: username ? {} : { username: t.transfer.enterUsername } };
  };

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (pending) return;
    const { username, found } = check(event.currentTarget);
    setProblem(undefined);
    setErrors(found);
    if (!username) {
      document.getElementById("transfer-username")?.focus();
      return;
    }
    setPending(true);
    try {
      await transferLibrary(owner, repo, username);
      onTransferred(username);
      onDone();
    } catch (error) {
      const onField =
        error instanceof HttpError &&
        (error.code === "unknown_account" || error.code === "invalid_grant");
      if (onField) {
        setErrors({ username: explainSharingError(error, language) });
        document.getElementById("transfer-username")?.focus();
      } else {
        setProblem({ message: explainSharingError(error, language), cause: error });
      }
    } finally {
      setPending(false);
    }
  }

  return (
    <form
      onSubmit={submit}
      onInput={(e) => setErrors(standingErrors(errors, check(e.currentTarget).found, e))}
      noValidate
    >
      <DialogTitle>{t.transfer.title(libraryId)}</DialogTitle>
      <DialogDescription>{t.transfer.description}</DialogDescription>
      <div className="mt-5">
        <FormAlert id="transfer-alert" {...problem} />
      </div>
      <Field
        id="transfer-username"
        label={t.transfer.username}
        autoComplete="off"
        autoCapitalize="none"
        spellCheck={false}
        error={errors.username}
      />
      <div className="mt-6 flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
        <Button variant="ghost" aria-disabled={pending} onClick={() => !pending && onDone()}>
          {c.cancel}
        </Button>
        <Button type="submit" variant="destructive-solid" pending={pending}>
          {t.transfer.submit}
        </Button>
      </div>
    </form>
  );
}
