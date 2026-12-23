import { memo, type ReactNode } from "react";

/**
 * What a dialog says about its target, kept while the dialog fades out: closing clears the target
 * at once, and the words around it would go blank on screen.
 */
export const KeepWhileClosing = memo(
  function KeepWhileClosing({ children }: { open: boolean; children: ReactNode }) {
    return children;
  },
  (_, next) => !next.open,
);
