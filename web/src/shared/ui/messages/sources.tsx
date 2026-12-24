import type { ReactNode } from "react";
import { defineMessages, plural } from "@/shared/lib/i18n";

/** Strings of the fields about a repository: its credential, paths and tag rules. */
export const sourceMessages = defineMessages(
  {
    credential: {
      fileTooBig: "That file is too big to be a deploy key.",
      token: "Access token",
      key: "Deploy key",
      pasteToken: "Paste the token",
      pasteKey: "Paste the private key",
      tokenHint:
        "A token that can read this repository. It is stored encrypted and never shown again.",
      keyHint:
        "The private half of a deploy key without a passphrase. Paste it or choose its file. It is stored encrypted and never shown again.",
      username: "User name (optional)",
      usernameHint:
        "Leave it empty for GitHub and GitLab. Bitbucket repository tokens use x-token-auth.",
      chooseFile: "Choose key file",
      keyRead: (file: string) => `Key read from ${file}.`,
    },
    paths: {
      include: "Only these paths",
      exclude: "Leave out",
      hint: (folder: ReactNode, glob: ReactNode): ReactNode => (
        <>
          One per line, relative to the repository root: a folder ({folder}), a file or a glob (
          {glob}). Empty means every Markdown, reStructuredText, AsciiDoc and DocBook (.sgml) file.
          A .txt or .xml file needs a path that names its suffix. Leaving a path out always wins.
        </>
      ),
    },
    rules: {
      legend: "Tags by path",
      hint: "Give articles a tag by where they live, so agents can filter by it. Added to the tags in each article's front matter.",
      full: (max: number) => ` You can have up to ${max} rules.`,
      path: "Path",
      tag: "Tag",
      pathFor: (n: number) => `Path for tag rule ${n}`,
      tagFor: (n: number) => `Tag for rule ${n}`,
      remove: (n: number) => `Remove tag rule ${n}`,
      add: "Add a tag rule",
    },
  },
  {
    credential: {
      fileTooBig: "Ten plik jest za duży, aby mógł być kluczem wdrożeniowym.",
      token: "Token dostępu",
      key: "Klucz wdrożeniowy",
      pasteToken: "Wklej token",
      pasteKey: "Wklej klucz prywatny",
      tokenHint:
        "Token z prawem odczytu tego repozytorium. Jest przechowywany w postaci zaszyfrowanej i nie zostanie już nigdy pokazany.",
      keyHint:
        "Prywatna część klucza wdrożeniowego bez hasła. Wklej ją lub wybierz plik z kluczem. Jest przechowywana w postaci zaszyfrowanej i nie zostanie już nigdy pokazana.",
      username: "Nazwa użytkownika (opcjonalnie)",
      usernameHint:
        "W przypadku GitHuba i GitLaba zostaw puste. Tokeny repozytoriów Bitbucket używają x-token-auth.",
      chooseFile: "Wybierz plik klucza",
      keyRead: (file) => `Wczytano klucz z pliku ${file}.`,
    },
    paths: {
      include: "Tylko te ścieżki",
      exclude: "Pomiń",
      hint: (folder, glob) => (
        <>
          Jedna na wiersz, względem katalogu głównego repozytorium: folder ({folder}), plik lub
          wzorzec glob ({glob}). Puste pole oznacza wszystkie pliki Markdown, reStructuredText,
          AsciiDoc i DocBook (.sgml). Plik .txt lub .xml wymaga ścieżki wskazującej rozszerzenie.
          Pominięcie ścieżki ma zawsze pierwszeństwo.
        </>
      ),
    },
    rules: {
      legend: "Tagi według ścieżki",
      hint: "Nadaj artykułom tag zależnie od tego, gdzie leżą, aby agenci mogli według niego filtrować. Dodawany do tagów z front matter każdego artykułu.",
      full: (max) =>
        ` Możesz mieć najwyżej ${plural.pl(max, { one: "# regułę", few: "# reguły", many: "# reguł" })}.`,
      path: "Ścieżka",
      tag: "Tag",
      pathFor: (n) => `Ścieżka reguły tagu ${n}`,
      tagFor: (n) => `Tag reguły ${n}`,
      remove: (n) => `Usuń regułę tagu ${n}`,
      add: "Dodaj regułę tagu",
    },
  },
);
