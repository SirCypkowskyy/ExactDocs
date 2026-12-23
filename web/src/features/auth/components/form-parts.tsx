import type { ReactNode } from "react";
import { Button } from "@/shared/ui/button";

/** Marked busy while pending, focus stays on it; the form handler ignores repeat submits. */
export function SubmitButton({
  pending,
  label,
  icon,
}: {
  pending: boolean;
  label: string;
  /** A leading icon. */
  icon?: ReactNode;
}): ReactNode {
  return (
    <Button type="submit" pending={pending} className="mt-1 w-full">
      {icon}
      {label}
    </Button>
  );
}
