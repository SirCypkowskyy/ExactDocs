import { AArrowDown, AArrowUp, Moon, Sun } from "lucide-react";
import { TEXT_SCALES } from "@/shared/config/preferences";
import { useMessages } from "@/shared/lib/i18n";
import { setPreferences, type TextScale, usePreferences } from "@/shared/lib/preferences";
import { cn } from "@/shared/lib/utils";
import { buttonVariants, IconButton } from "./button";
import { InterfaceMenu, LanguageMenu } from "./interface-controls/menus";
import { interfaceMessages } from "./interface-messages";

/*
 * The interface controls in the band (#486): text size, theme and language are one press away;
 * everything else (contrast, motion, font, spacing, links, targets) sits in one menu whose last item opens
 * Account → Interface. They change the preferences store, which applies at once and, when signed
 * in, saves to the account.
 */

export { InterfaceMenu, LanguageMenu } from "./interface-controls/menus";

/**
 * The band's square icon button as classes, for a trigger that cannot be an `IconButton` (a
 * Sheet trigger with its own name): 44 px on touch, 36 px with a mouse, press 0.94.
 */
export const bandIconButton = cn(buttonVariants({ variant: "band", size: "icon" }));

const scaleIndex = (scale: TextScale) => TEXT_SCALES.indexOf(scale);

/** Smaller and larger text: one step of 90, 100, 110, 125, 150 %. */
export function TextSizeControl({ className }: { className?: string }) {
  const { prefs } = usePreferences();
  const t = useMessages(interfaceMessages);
  const i = scaleIndex(prefs.text_scale);
  const step = (delta: number) => {
    const next = TEXT_SCALES[i + delta];
    if (next) setPreferences({ text_scale: next });
  };
  return (
    // biome-ignore lint/a11y/useSemanticElements: a group of two buttons, not a form fieldset
    <div role="group" aria-label={t.textSize(prefs.text_scale)} className={cn("flex", className)}>
      <IconButton
        variant="band"
        label={t.smallerText}
        shortcut="Ctrl −"
        disabled={i <= 0}
        onClick={() => step(-1)}
      >
        <AArrowDown aria-hidden="true" data-icon-motion="down" />
      </IconButton>
      <IconButton
        variant="band"
        label={t.largerText}
        shortcut="Ctrl +"
        disabled={i >= TEXT_SCALES.length - 1}
        onClick={() => step(1)}
      >
        <AArrowUp aria-hidden="true" data-icon-motion="up" />
      </IconButton>
    </div>
  );
}

/**
 * Light or dark in one press. The icon turns over (a quarter turn with a cross-fade), the page
 * cross-fades; "follow the system" lives in the interface menu and on the Interface tab.
 */
export function ThemeButton({ className }: { className?: string }) {
  const { resolved } = usePreferences();
  const t = useMessages(interfaceMessages);
  // What the page shows right now wins over the media query (they can disagree for a moment).
  const dark =
    typeof document !== "undefined"
      ? document.documentElement.classList.contains("dark")
      : resolved === "dark";
  const next = dark ? "light" : "dark";
  const label = next === "dark" ? t.darkTheme : t.lightTheme;
  return (
    <IconButton
      variant="band"
      label={label}
      className={cn("overflow-hidden", className)}
      onClick={() => setPreferences({ theme: next })}
    >
      <Sun
        aria-hidden="true"
        className="absolute transition-[opacity,transform] duration-(--dur) ease-(--ease-out) dark:scale-75 dark:-rotate-90 dark:opacity-0 motion-reduce:transition-opacity"
      />
      <Moon
        aria-hidden="true"
        className="absolute scale-75 rotate-90 opacity-0 transition-[opacity,transform] duration-(--dur) ease-(--ease-out) dark:scale-100 dark:rotate-0 dark:opacity-100 motion-reduce:transition-opacity"
      />
    </IconButton>
  );
}

/**
 * The band's interface console: text size, theme, language and the interface menu as one bordered group,
 * so they read as one instrument instead of loose icons. Text size hides below `sm`.
 */
export function InterfaceCluster({ className }: { className?: string }) {
  return (
    <div
      className={cn(
        "flex items-center rounded-lg border border-border bg-background/70 p-0.5 dark:bg-background/40 [&_button]:size-10 fine:[&_button]:size-8 [&_button]:rounded-md",
        className,
      )}
    >
      <TextSizeControl className="hidden sm:flex" />
      <span aria-hidden="true" className="mx-0.5 hidden h-4 w-px bg-border sm:block" />
      <ThemeButton />
      <LanguageMenu />
      <InterfaceMenu />
    </div>
  );
}
