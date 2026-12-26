import { Switch as S } from "radix-ui";
import { useId } from "react";

/**
 * One on/off preference: its name, a sentence on what it does, and a switch. Exported so a
 * feature can add a setting of its own to the tab (through `InterfaceSettings`' children).
 */
export function PreferenceToggle({
  label,
  description,
  checked,
  onChange,
  disabled,
}: {
  label: string;
  description: React.ReactNode;
  checked: boolean;
  onChange: (value: boolean) => void;
  /** Shown but not changeable now; say why in `description`. */
  disabled?: boolean | undefined;
}) {
  const id = useId();
  return (
    <div className="grid gap-3 md:grid-cols-[minmax(0,15rem)_1fr] md:gap-8">
      <label htmlFor={id} className="cursor-pointer text-section font-semibold">
        {label}
      </label>
      <div className="flex items-start justify-between gap-6">
        <div className="text-body text-muted-foreground" id={`${id}-d`}>
          {description}
        </div>
        <S.Root
          id={id}
          checked={checked}
          onCheckedChange={onChange}
          disabled={disabled}
          aria-describedby={`${id}-d`}
          className="relative inline-flex h-6 w-10 flex-none cursor-pointer items-center rounded-full border border-input bg-secondary p-0.5 outline-none transition-colors duration-(--dur) ease-(--ease-out) focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 focus-visible:ring-offset-background data-[state=checked]:border-selection data-[state=checked]:bg-selection disabled:cursor-not-allowed disabled:opacity-50 [&::before]:absolute [&::before]:-inset-2.5 [&::before]:content-['']"
        >
          <S.Thumb className="block size-4.5 rounded-full bg-background ring-1 ring-input transition-transform duration-(--dur) ease-(--ease-out) data-[state=checked]:translate-x-4" />
        </S.Root>
      </div>
    </div>
  );
}
