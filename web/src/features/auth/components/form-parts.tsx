import type { ReactNode } from "react";
import { Button } from "@/shared/ui/button";

/** `aria-disabled` while busy keeps focus on the button; the form handler ignores repeat submits. */
export function SubmitButton({
  pending,
  idle,
  busy,
  icon,
}: {
  pending: boolean;
  idle: string;
  busy: string;
  /** A leading icon. */
  icon?: ReactNode;
}): ReactNode {
  return (
    <Button type="submit" pending={pending} className="mt-1 w-full">
      {icon}
      {pending ? busy : idle}
    </Button>
  );
}
