import { AlertDialog, Dialog } from "radix-ui";
import * as React from "react";
import { dialogOverlay, dialogPanel } from "@/shared/config/recipes";
import { cn } from "@/shared/lib/utils";

export const DialogRoot = Dialog.Root;
export const DialogTrigger = Dialog.Trigger;
export const DialogTitle = ({ className, ...p }: React.ComponentProps<typeof Dialog.Title>) => (
  <Dialog.Title className={cn("text-title font-semibold tracking-tight", className)} {...p} />
);
export const DialogDescription = ({
  className,
  ...p
}: React.ComponentProps<typeof Dialog.Description>) => (
  <Dialog.Description className={cn("mt-2 text-body text-muted-foreground", className)} {...p} />
);

type AutoFocusHandlers = Pick<
  React.ComponentProps<typeof Dialog.Content>,
  "onOpenAutoFocus" | "onCloseAutoFocus"
>;

/**
 * Sends focus back, when a dialog closes, to what had it when the dialog opened (the button or
 * menu that asked), unless the caller sends it elsewhere. Radix only knows its own Trigger, and
 * most dialogs are opened from state, so without this focus would fall to the page.
 */
export function useReturnFocus({
  onOpenAutoFocus,
  onCloseAutoFocus,
}: AutoFocusHandlers): Required<AutoFocusHandlers> {
  const opener = React.useRef<HTMLElement | null>(null);
  return {
    onOpenAutoFocus: (event) => {
      opener.current =
        document.activeElement instanceof HTMLElement ? document.activeElement : null;
      onOpenAutoFocus?.(event);
    },
    onCloseAutoFocus: (event) => {
      onCloseAutoFocus?.(event);
      if (!event.defaultPrevented && opener.current?.isConnected) {
        event.preventDefault();
        opener.current.focus();
      }
    },
  };
}

export function DialogContent({
  className,
  onOpenAutoFocus,
  onCloseAutoFocus,
  ...p
}: React.ComponentProps<typeof Dialog.Content>) {
  const focus = useReturnFocus({ onOpenAutoFocus, onCloseAutoFocus });
  return (
    <Dialog.Portal>
      <Dialog.Overlay className={dialogOverlay} />
      <Dialog.Content className={cn(dialogPanel, className)} {...p} {...focus} />
    </Dialog.Portal>
  );
}

export const ConfirmRoot = AlertDialog.Root;
export const ConfirmCancel = AlertDialog.Cancel;
export const ConfirmAction = AlertDialog.Action;
export const ConfirmTitle = ({
  className,
  ...p
}: React.ComponentProps<typeof AlertDialog.Title>) => (
  <AlertDialog.Title className={cn("text-title font-semibold tracking-tight", className)} {...p} />
);
export const ConfirmDescription = ({
  className,
  ...p
}: React.ComponentProps<typeof AlertDialog.Description>) => (
  <AlertDialog.Description
    className={cn("mt-2 text-body text-muted-foreground", className)}
    {...p}
  />
);

export function ConfirmContent({
  className,
  ...p
}: React.ComponentProps<typeof AlertDialog.Content>) {
  return (
    <AlertDialog.Portal>
      <AlertDialog.Overlay className={dialogOverlay} />
      <AlertDialog.Content className={cn(dialogPanel, className)} {...p} />
    </AlertDialog.Portal>
  );
}
