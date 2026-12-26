import { Link } from "@tanstack/react-router";
import { Accessibility, Check, SlidersHorizontal } from "lucide-react";
import { DropdownMenu as M } from "radix-ui";
import { LANGUAGE_NAMES, LANGUAGES } from "@/shared/config/preferences";
import { menuContent, menuItem, menuLabel, menuSeparator } from "@/shared/config/recipes";
import { useMessages } from "@/shared/lib/i18n";
import {
  type Contrast,
  type Font,
  type LanguageChoice,
  type Motion,
  resolveLanguage,
  setPreferences,
  usePreferences,
} from "@/shared/lib/preferences";
import { cn } from "@/shared/lib/utils";
import { IconButton } from "../button";
import { interfaceMessages } from "../interface-messages";

/* The band's two menus: every other preference, and the language. */

function RadioRow<T extends string>({
  value,
  lang,
  children,
}: {
  value: T;
  lang?: string;
  children: React.ReactNode;
}) {
  return (
    <M.RadioItem value={value} lang={lang} className={menuItem}>
      <span className="flex-1">{children}</span>
      <M.ItemIndicator>
        <Check aria-hidden="true" data-icon-motion="draw" className="text-selection" />
      </M.ItemIndicator>
    </M.RadioItem>
  );
}

function CheckRow({
  checked,
  onChange,
  children,
}: {
  checked: boolean;
  onChange: (value: boolean) => void;
  children: React.ReactNode;
}) {
  return (
    <M.CheckboxItem
      checked={checked}
      onCheckedChange={(v) => onChange(v === true)}
      onSelect={(e) => e.preventDefault()}
      className={menuItem}
    >
      <span className="flex-1">{children}</span>
      <M.ItemIndicator>
        <Check aria-hidden="true" data-icon-motion="draw" className="text-selection" />
      </M.ItemIndicator>
    </M.CheckboxItem>
  );
}

/** Everything else, in one menu. `settings` is where "All interface settings" goes. */
export function InterfaceMenu({
  settings = "/account",
  className,
}: {
  settings?: "/account" | null;
  className?: string;
}) {
  const { prefs } = usePreferences();
  const t = useMessages(interfaceMessages);
  const changed =
    prefs.contrast !== "standard" ||
    prefs.motion !== "system" ||
    prefs.font !== "default" ||
    prefs.text_spacing !== "standard" ||
    prefs.underline_links ||
    prefs.large_targets ||
    !prefs.library_logos ||
    !prefs.code_colours;
  return (
    <M.Root modal={false}>
      <M.Trigger asChild>
        <IconButton variant="band" label={t.interfaceAndAccessibility} className={className}>
          <Accessibility aria-hidden="true" data-icon-motion="pop" />
          {changed && (
            <span
              aria-hidden="true"
              className="absolute top-2 right-2 size-1.5 rounded-full bg-selection fine:top-1.5 fine:right-1.5"
            />
          )}
        </IconButton>
      </M.Trigger>
      <M.Portal>
        <M.Content
          align="end"
          sideOffset={6}
          collisionPadding={8}
          className={cn(menuContent, "w-64")}
        >
          <M.Label className={menuLabel}>{t.theme}</M.Label>
          <M.RadioGroup
            value={prefs.theme}
            onValueChange={(v) => setPreferences({ theme: v as typeof prefs.theme })}
          >
            <RadioRow value="light">{t.light}</RadioRow>
            <RadioRow value="dark">{t.dark}</RadioRow>
            <RadioRow value="system">{t.followSystem}</RadioRow>
          </M.RadioGroup>
          <M.Separator className={menuSeparator} />
          <CheckRow
            checked={prefs.contrast === "more"}
            onChange={(v) => setPreferences({ contrast: (v ? "more" : "standard") as Contrast })}
          >
            {t.moreContrast}
          </CheckRow>
          <CheckRow
            checked={prefs.motion === "reduced"}
            onChange={(v) => setPreferences({ motion: (v ? "reduced" : "system") as Motion })}
          >
            {t.reduceMotion}
          </CheckRow>
          <CheckRow
            checked={prefs.font === "hyperlegible" || prefs.font === "dyslexic"}
            onChange={(v) => setPreferences({ font: (v ? "hyperlegible" : "default") as Font })}
          >
            {t.easierFont}
          </CheckRow>
          <CheckRow
            checked={prefs.text_spacing === "wide"}
            onChange={(v) => setPreferences({ text_spacing: v ? "wide" : "standard" })}
          >
            {t.widerSpacing}
          </CheckRow>
          <CheckRow
            checked={prefs.underline_links}
            onChange={(v) => setPreferences({ underline_links: v })}
          >
            {t.underlineLinks}
          </CheckRow>
          <CheckRow
            checked={prefs.large_targets}
            onChange={(v) => setPreferences({ large_targets: v })}
          >
            {t.largerTargets}
          </CheckRow>
          <CheckRow
            checked={prefs.library_logos}
            onChange={(v) => setPreferences({ library_logos: v })}
          >
            {t.libraryLogos}
          </CheckRow>
          <CheckRow
            checked={prefs.code_colours}
            onChange={(v) => setPreferences({ code_colours: v })}
          >
            {t.codeColours}
          </CheckRow>
          {settings && (
            <>
              <M.Separator className={menuSeparator} />
              <M.Item asChild className={menuItem}>
                <Link to={settings} search={{ tab: "interface" }}>
                  <SlidersHorizontal
                    aria-hidden="true"
                    data-icon-motion="cog"
                    className="text-muted-foreground"
                  />
                  <span className="flex-1">{t.allSettings}</span>
                </Link>
              </M.Item>
            </>
          )}
        </M.Content>
      </M.Portal>
    </M.Root>
  );
}

/**
 * The language in one menu: the code of the language the UI speaks now (EN, PL) on the button,
 * each language named in itself in the list, and "browser language" to follow the browser.
 */
export function LanguageMenu({ className }: { className?: string }) {
  const { prefs, language } = usePreferences();
  const t = useMessages(interfaceMessages);
  const browser = LANGUAGE_NAMES[resolveLanguage("system")];
  return (
    <M.Root modal={false}>
      <M.Trigger asChild>
        <IconButton
          variant="band"
          label={t.languageNow(LANGUAGE_NAMES[language])}
          className={className}
        >
          <span aria-hidden="true" className="text-small font-semibold tracking-wide uppercase">
            {language}
          </span>
        </IconButton>
      </M.Trigger>
      <M.Portal>
        <M.Content
          align="end"
          sideOffset={6}
          collisionPadding={8}
          className={cn(menuContent, "w-60")}
        >
          <M.Label className={menuLabel}>{t.language}</M.Label>
          <M.RadioGroup
            value={prefs.language}
            onValueChange={(v) => setPreferences({ language: v as LanguageChoice })}
          >
            {LANGUAGES.map((code) => (
              <RadioRow key={code} value={code} lang={code}>
                {LANGUAGE_NAMES[code]}
              </RadioRow>
            ))}
            <M.Separator className={menuSeparator} />
            <RadioRow value="system">{t.followBrowser(browser)}</RadioRow>
          </M.RadioGroup>
        </M.Content>
      </M.Portal>
    </M.Root>
  );
}
