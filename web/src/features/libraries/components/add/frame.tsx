import { Link } from "@tanstack/react-router";
import { ArrowLeft, LibraryBig, Plus, Search, X } from "lucide-react";
import type { ReactNode, Ref } from "react";
import { common, useMessages } from "@/shared/lib/i18n";
import { Button, buttonVariants } from "@/shared/ui/button";
import { Page, PageHeader } from "@/shared/ui/page";
import { addMessages } from "../../messages/add";
import { type AddPhase, AddSteps } from "../add-steps";

/* What stands around the add form: the title, the steps and the buttons. */

interface Actions {
  pending: boolean;
  checked: boolean;
  /** Something above has to be done first, and its button is the main one. */
  waiting: boolean;
}

/** `aria-disabled` while busy keeps focus on the button; the submit handler ignores repeats. */
function SubmitButton({ pending, checked, waiting }: Actions) {
  const t = useMessages(addMessages);
  return (
    <Button
      type="submit"
      variant={waiting ? "outline" : "default"}
      pending={pending}
      className="min-w-36"
    >
      {checked ? (
        <Plus aria-hidden="true" data-icon-motion="turn" />
      ) : (
        <Search aria-hidden="true" data-icon-motion="tilt" />
      )}
      {checked ? t.addLibrary : t.checkRepository}
    </Button>
  );
}

export function FormActions(actions: Actions) {
  const c = useMessages(common);
  return (
    <div className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
      <Link to="/" className={buttonVariants({ variant: "ghost" })}>
        <X aria-hidden="true" data-icon-motion="turn" />
        {c.cancel}
      </Link>
      <SubmitButton {...actions} />
    </div>
  );
}

/** The way back to the list, above the title. */
function BackToList() {
  const t = useMessages(addMessages);
  return (
    <Link
      to="/"
      className="-ml-2 inline-flex min-h-11 items-center gap-1.5 rounded-md px-2 text-body text-muted-foreground outline-none transition-colors duration-(--dur-fast) hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring md:min-h-8"
    >
      <ArrowLeft aria-hidden="true" data-icon-motion="back" className="size-4" />
      {t.backToList}
    </Link>
  );
}

export function AddFrame({
  phase,
  added,
  heading,
  children,
}: {
  phase: AddPhase;
  added: boolean;
  heading: Ref<HTMLHeadingElement>;
  children: ReactNode;
}) {
  const t = useMessages(addMessages);
  return (
    <Page>
      <PageHeader
        above={<BackToList />}
        {...(!added && { headingRef: heading })}
        icon={<LibraryBig />}
        title={added ? t.importTitle : t.title}
        description={added ? t.importDescription : t.description}
      />
      <div className="lg:grid lg:grid-cols-[13rem_minmax(0,42rem)] lg:gap-12">
        <AddSteps phase={phase} />
        <div>{children}</div>
      </div>
    </Page>
  );
}
