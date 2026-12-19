import type * as React from "react";
import { control, controlHeight } from "@/shared/config/recipes";
import { cn } from "@/shared/lib/utils";

function Input({ className, ...props }: React.ComponentProps<"input">) {
  return <input className={cn(control, controlHeight, "px-3", className)} {...props} />;
}

export { Input };
