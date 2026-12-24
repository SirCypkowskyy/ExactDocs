import type { ReactNode } from "react";
import { defineMessages, formatNumber, plural } from "@/shared/lib/i18n";

/** The article pane's strings: the article around its text, its tags and the renderer's own words. */
export const articleMessages = defineMessages(
  {
    article: {
      viewFileOn: (host: string | undefined) => `View file on ${host ?? "the host"}`,
      viewOn: (host: string | undefined) => `View on ${host ?? "the host"}`,
      atCommit: (sha: string) => `at commit ${sha} (opens a new tab)`,
      commit: "Commit",
      opensNewTab: "(opens a new tab)",
      notIn: (ref: ReactNode) => <>Not in {ref}</>,
      hasNo: (ref: string, path: ReactNode) => (
        <>
          {ref} has no {path}. It may have been added later, moved or removed.
        </>
      ),
      closeMatches: (ref: string) => `Close matches in ${ref}`,
      showRoot: (ref: string) => `Show the root of ${ref}`,
      openPathIn: (ref: string) => `Open this path in ${ref}`,
      view: "View",
      rendered: "Rendered",
      source: "Source",
      mdxNotice: "MDX: imports and components are shown as source, not run.",
      rendererFailed: "Couldn't load the article renderer.",
      rendererFailedHint:
        "Your connection may have dropped, or ExactDocs was updated. The file itself is fine.",
      viewSource: "View source",
      sourceText: "Source text",
      largeFile: (kb: number) => `This file is ${kb} kB, so it opens as source.`,
      renderAnyway: "Render it anyway",
      movedFrom: (path: ReactNode, ref: string) => (
        <>
          Moved from {path} in {ref}
        </>
      ),
      articleText: "Article text",
      contents: "Contents",
      loading: (path: string) => `Loading ${path}`,
      loadFailed: "Couldn't load this article",
      onThisPage: "On this page",
      sections: (count: number) => plural.en(count, { one: "# section", other: "# sections" }),
    },
    tags: {
      invalid: (max: number) =>
        `A tag starts with a letter or digit and goes on with letters, digits and . _ + - (${max} characters at most).`,
      duplicate: "This article already has that tag.",
      tooMany: (max: number) => `An article path takes at most ${max} tags by hand.`,
      signIn: "Sign in again to change tags.",
      gone: "This library is no longer imported. Reload the page.",
      saveFailed: "The tags could not be saved.",
      setOn: (path: ReactNode) => <>set on {path}</>,
      removeTag: (tag: string) => `Remove tag ${tag}`,
      removeTagSetOn: (tag: string, path: string) => `Remove tag ${tag}, set on ${path}`,
      newTag: "New tag",
      add: "Add",
      hint: "For this path in every version of the library, and where it was renamed to later.",
      added: "Tag added",
      removed: "Tag removed",
      undo: "Undo",
      region: "Tags",
      fromFile: "From the file",
      fromFrontMatter: "Tags from front matter",
      fromRules: "From path rules",
      fromRulesList: "Tags from path rules",
      imported: "Imported",
      importedList: "Tags from front matter or path rules",
      importedNote:
        "This version was imported before ExactDocs kept which is which. Importing it again, or changing a tag rule, tells them apart.",
      addedHere: "Added here",
      addedList: "Tags added by hand",
      addTag: "Add tag",
      kept: (tag: string) => `${tag} stays on this article: its import gives it too.`,
    },
    render: {
      pressCtrlC: "Press Ctrl+C",
      copyFailed: "Copy failed",
      code: "code",
      file: "file",
      plainText: "Text",
      noImage: (alt: string) => `Image not available: ${alt || "Image"}`,
      linkTo: (heading: string) => `Link to ${heading}`,
      done: "Done",
      notDone: "Not done",
      table: (name: string) => (name ? `Table: ${name}` : "Table"),
      variant: { note: "Note", tip: "Tip", warning: "Warning", danger: "Danger" },
    },
  },
  {
    article: {
      viewFileOn: (host) =>
        host ? `Zobacz plik w serwisie ${host}` : "Zobacz plik w repozytorium",
      viewOn: (host) => (host ? `Zobacz w serwisie ${host}` : "Zobacz w repozytorium"),
      atCommit: (sha) => `w commicie ${sha} (otwiera się w nowej karcie)`,
      commit: "Commit",
      opensNewTab: "(otwiera się w nowej karcie)",
      notIn: (ref) => <>Brak w wersji {ref}</>,
      hasNo: (ref, path) => (
        <>
          W {ref} nie ma pliku {path}. Mógł zostać dodany później, przeniesiony lub usunięty.
        </>
      ),
      closeMatches: (ref) => `Podobne ścieżki w ${ref}`,
      showRoot: (ref) => `Pokaż katalog główny ${ref}`,
      openPathIn: (ref) => `Otwórz tę ścieżkę w ${ref}`,
      view: "Widok",
      rendered: "Podgląd",
      source: "Źródło",
      mdxNotice: "MDX: importy i komponenty są pokazane jako kod źródłowy, a nie uruchamiane.",
      rendererFailed: "Nie udało się wczytać modułu wyświetlającego artykuły.",
      rendererFailedHint:
        "Być może Twoje połączenie zostało przerwane albo ExactDocs został zaktualizowany. Sam plik jest w porządku.",
      viewSource: "Pokaż źródło",
      sourceText: "Tekst źródłowy",
      largeFile: (kb) => `Ten plik ma ${formatNumber(kb, "pl")} kB, więc otwiera się jako źródło.`,
      renderAnyway: "Pokaż podgląd mimo to",
      movedFrom: (path, ref) => (
        <>
          Przeniesiono z {path} w {ref}
        </>
      ),
      articleText: "Treść artykułu",
      contents: "Spis treści",
      loading: (path) => `Wczytywanie ${path}`,
      loadFailed: "Nie udało się wczytać artykułu",
      onThisPage: "Na tej stronie",
      sections: (count) => plural.pl(count, { one: "# sekcja", few: "# sekcje", many: "# sekcji" }),
    },
    tags: {
      invalid: (max) =>
        `Tag zaczyna się od litery lub cyfry, a dalej może zawierać litery, cyfry oraz . _ + - (najwyżej ${plural.pl(max, { one: "# znak", few: "# znaki", many: "# znaków" })}).`,
      duplicate: "Ten artykuł ma już ten tag.",
      tooMany: (max) =>
        `Do ścieżki artykułu można ręcznie dodać najwyżej ${plural.pl(max, { one: "# tag", few: "# tagi", many: "# tagów" })}.`,
      signIn: "Zaloguj się ponownie, aby zmienić tagi.",
      gone: "Ta biblioteka nie jest już zaimportowana. Odśwież stronę.",
      saveFailed: "Nie udało się zapisać tagów.",
      setOn: (path) => <>przypisany do {path}</>,
      removeTag: (tag) => `Usuń tag ${tag}`,
      removeTagSetOn: (tag, path) => `Usuń tag ${tag}, przypisany do ${path}`,
      newTag: "Nowy tag",
      add: "Dodaj",
      hint: "Dla tej ścieżki we wszystkich wersjach biblioteki, także po późniejszej zmianie nazwy.",
      added: "Dodano tag",
      removed: "Usunięto tag",
      undo: "Cofnij",
      region: "Tagi",
      fromFile: "Z pliku",
      fromFrontMatter: "Tagi z front matter",
      fromRules: "Z reguł ścieżek",
      fromRulesList: "Tagi z reguł ścieżek",
      imported: "Zaimportowane",
      importedList: "Tagi z front matter lub reguł ścieżek",
      importedNote:
        "Tę wersję zaimportowano, zanim ExactDocs zaczął zapisywać pochodzenie tagów. Ponowny import albo zmiana reguły tagów pozwoli je rozróżnić.",
      addedHere: "Dodane tutaj",
      addedList: "Tagi dodane ręcznie",
      addTag: "Dodaj tag",
      kept: (tag) => `${tag} pozostaje przy tym artykule: nadaje go również import.`,
    },
    render: {
      pressCtrlC: "Naciśnij Ctrl+C",
      copyFailed: "Błąd kopiowania",
      code: "kod",
      file: "plik",
      plainText: "Tekst",
      noImage: (alt) => `Obraz niedostępny: ${alt || "Obraz"}`,
      linkTo: (heading) => `Link do nagłówka „${heading}”`,
      done: "Wykonane",
      notDone: "Niewykonane",
      table: (name) => (name ? `Tabela: ${name}` : "Tabela"),
      variant: {
        note: "Uwaga",
        tip: "Porada",
        warning: "Ostrzeżenie",
        danger: "Niebezpieczeństwo",
      },
    },
  },
);
