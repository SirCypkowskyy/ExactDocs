import type { ReactNode } from "react";
import { defineMessages, plural } from "@/shared/lib/i18n";
import { articleMessages } from "./messages/article";
import type { Version } from "./model/browse";

/*
 * The browse slice's strings: the library page, the article pane, the file tree, the version
 * picker, the tag editor and the renderer's own controls. The documentation itself (titles, text,
 * paths, refs, the name of a callout as the file writes it) is the library's and stays as it is.
 */

type RefKind = Version["kind"];

const capitalize = (text: string) => text.charAt(0).toUpperCase() + text.slice(1);

export const messages = defineMessages(
  {
    page: {
      browsing: (ref: ReactNode) => <>Browsing {ref}</>,
      readArticle: "Read an article",
      readArticleHint: (sha: ReactNode) => (
        <>Pick a file from the tree. The text is exactly as imported from commit {sha}.</>
      ),
      searchVersion: (ref: string) => `Search ${ref}`,
      searchHint: "Every article of this version, and nothing from another one",
      press: (key: ReactNode) => <>(press {key})</>,
      libraries: "Libraries",
      opensRepository: "(opens the repository)",
      imported: (kind: RefKind) => (kind === "tag" ? "Imported" : `${capitalize(kind)} · imported`),
      share: "Share",
      settings: "Settings",
      nothingImported: "Nothing imported yet",
      noVersions: "Its versions appear here as their imports finish.",
      seeJobs: "Show its jobs",
      searchRegion: "Search",
      articleRegion: "Article",
      loading: "Loading the library",
      unknownVersion: (missing: ReactNode, shown: ReactNode) => (
        <>
          {missing} is not an imported version of this library. Showing {shown} instead.
        </>
      ),
    },
    table: {
      articles: "Articles",
      findArticle: "Find an article",
      pathOrTitle: "Path or title",
      path: "Path",
      title: "Title",
      tags: "Tags",
      moreTags: (n: number, path: string) =>
        `${plural.en(n, { one: "# more tag", other: "# more tags" })} of ${path}`,
      tagsOf: (path: string) => `Tags of ${path}`,
      size: "Size",
      loadFailed: "Couldn't load articles.",
      retry: "Retry",
      noMatch: "No articles match these filters.",
      none: "No articles.",
      noneHint: "The import found no documentation, or the path filters left every file out.",
      count: (count: number) => plural.en(count, { one: "# article", other: "# articles" }),
      folder: "Folder",
      open: "Open",
      copyPath: "Copy path",
      copyLink: "Copy link to this version",
      openOn: (host: string | undefined) => `Open on ${host ?? "the host"}`,
      inFolder: "Show this folder's articles",
      pathCopied: "Path copied",
      linkCopied: "Link copied",
    },
    notFound: {
      title: "Library not found",
      allLibraries: "All libraries",
      body: (name: ReactNode) => (
        <>ExactDocs has no library {name}. Check the address, or pick one from the list.</>
      ),
    },
    ...articleMessages.en,
    tree: {
      files: "Files",
      browseFiles: "Browse files",
      filesOf: (ref: string) => `Files of ${ref}`,
      loadingFiles: "Loading files",
      filesFailed: (ref: string) => `Couldn't load the files of ${ref}.`,
      noneTagged: (tags: readonly string[]) => `No articles tagged ${tags.join(" or ")}`,
      nothingHere: "Nothing imported here",
      noneWithTags: (ref: string, count: number) =>
        `${ref} has no article with ${count > 1 ? "any of these tags" : "this tag"}.`,
      showAll: "Show all articles",
      moreFailed: (folder: string) => `Couldn't load ${folder || "more files"}. Try again`,
      loadingMore: "Loading more",
      showMore: (folder: string) => (folder ? `Show more in ${folder}` : "Show more files"),
      file: "File",
      loading: "Loading",
    },
    versions: {
      default: "default",
      pinnedDefault: "pinned default",
      trigger: (ref: string) => `Version: ${ref}. Change version`,
      switching: (ref: string, to: string) => `Version: ${ref}, switching to ${to}. Change version`,
      filterPlaceholder: (count: number) =>
        plural.en(count, { one: "Filter # version", other: "Filter # versions" }),
      filter: "Filter versions",
      clearFilter: "Clear filter",
      list: "Versions",
      kind: { branch: "branch", commit: "commit" },
      noMatch: (filter: string) => `No version matches "${filter}".`,
      gone: "That version or library is no longer imported. Reload the page.",
      signIn: "Sign in again to change this.",
      changeFailed: "The default could not be changed.",
      setToast: "Default version set",
      unpinnedToast: "Default version unpinned",
      followsRule: "It follows the default-version rule again.",
      setTo: (ref: string) => `Default version set to ${ref}.`,
      unpinned: "Default version unpinned.",
      pinAs: (ref: ReactNode) => <>Pin {ref} as default</>,
      unpin: "Unpin default",
      backToAutomatic: "back to automatic",
    },
  },
  {
    page: {
      browsing: (ref) => <>Przeglądasz {ref}</>,
      readArticle: "Przeczytaj artykuł",
      readArticleHint: (sha) => (
        <>Wybierz plik z drzewa. Tekst jest dokładnie taki, jak zaimportowano go z commita {sha}.</>
      ),
      searchVersion: (ref) => `Przeszukaj ${ref}`,
      searchHint: "Wszystkie artykuły tej wersji i nic spoza niej",
      press: (key) => <>(naciśnij {key})</>,
      libraries: "Biblioteki",
      opensRepository: "(otwiera repozytorium)",
      imported: (kind) =>
        ({
          tag: "Zaimportowano",
          branch: "Gałąź · zaimportowano",
          commit: "Commit · zaimportowano",
        })[kind],
      share: "Udostępnij",
      settings: "Ustawienia",
      nothingImported: "Nic jeszcze nie zaimportowano",
      noVersions: "Jej wersje pojawią się tutaj, gdy skończą się ich importy.",
      seeJobs: "Pokaż jej zadania",
      searchRegion: "Wyszukiwanie",
      articleRegion: "Artykuł",
      loading: "Wczytywanie biblioteki",
      unknownVersion: (missing, shown) => (
        <>
          {missing} nie jest zaimportowaną wersją tej biblioteki. Wyświetlana jest wersja {shown}.
        </>
      ),
    },
    table: {
      articles: "Artykuły",
      findArticle: "Znajdź artykuł",
      pathOrTitle: "Ścieżka lub tytuł",
      path: "Ścieżka",
      title: "Tytuł",
      tags: "Tagi",
      moreTags: (n, path) =>
        `${plural.pl(n, { one: "Jeszcze # tag", few: "Jeszcze # tagi", many: "Jeszcze # tagów" })}: ${path}`,
      tagsOf: (path) => `Tagi: ${path}`,
      size: "Rozmiar",
      loadFailed: "Nie udało się wczytać artykułów.",
      retry: "Ponów",
      noMatch: "Żaden artykuł nie pasuje do tych filtrów.",
      none: "Brak artykułów.",
      noneHint: "Import nie znalazł dokumentacji albo filtry ścieżek pominęły wszystkie pliki.",
      count: (count) =>
        plural.pl(count, { one: "# artykuł", few: "# artykuły", many: "# artykułów" }),
      folder: "Folder",
      open: "Otwórz",
      copyPath: "Kopiuj ścieżkę",
      copyLink: "Kopiuj link do tej wersji",
      openOn: (host) => (host ? `Otwórz w serwisie ${host}` : "Otwórz w repozytorium"),
      inFolder: "Pokaż artykuły z tego folderu",
      pathCopied: "Skopiowano ścieżkę",
      linkCopied: "Skopiowano link",
    },
    notFound: {
      title: "Nie znaleziono biblioteki",
      allLibraries: "Wszystkie biblioteki",
      body: (name) => (
        <>ExactDocs nie ma biblioteki {name}. Sprawdź adres albo wybierz bibliotekę z listy.</>
      ),
    },
    ...articleMessages.pl,
    tree: {
      files: "Pliki",
      browseFiles: "Przeglądaj pliki",
      filesOf: (ref) => `Pliki wersji ${ref}`,
      loadingFiles: "Wczytywanie plików",
      filesFailed: (ref) => `Nie udało się wczytać plików wersji ${ref}.`,
      noneTagged: (tags) => `Brak artykułów z tagiem ${tags.join(" lub ")}`,
      nothingHere: "Nic tu nie zaimportowano",
      noneWithTags: (ref, count) =>
        `W ${ref} nie ma artykułu z ${count > 1 ? "żadnym z tych tagów" : "tym tagiem"}.`,
      showAll: "Pokaż wszystkie artykuły",
      moreFailed: (folder) =>
        folder
          ? `Nie udało się wczytać folderu ${folder}. Spróbuj ponownie`
          : "Nie udało się wczytać kolejnych plików. Spróbuj ponownie",
      loadingMore: "Wczytywanie kolejnych",
      showMore: (folder) => (folder ? `Pokaż więcej w ${folder}` : "Pokaż więcej plików"),
      file: "Plik",
      loading: "Wczytywanie",
    },
    versions: {
      default: "domyślna",
      pinnedDefault: "przypięta domyślna",
      trigger: (ref) => `Wersja: ${ref}. Zmień wersję`,
      switching: (ref, to) => `Wersja: ${ref}, przełączanie na ${to}. Zmień wersję`,
      filterPlaceholder: (count) =>
        plural.pl(count, {
          one: "Filtruj # wersję",
          few: "Filtruj # wersje",
          many: "Filtruj # wersji",
        }),
      filter: "Filtruj wersje",
      clearFilter: "Wyczyść filtr",
      list: "Wersje",
      kind: { branch: "gałąź", commit: "commit" },
      noMatch: (filter) => `Żadna wersja nie pasuje do „${filter}”.`,
      gone: "Ta wersja lub biblioteka nie jest już zaimportowana. Odśwież stronę.",
      signIn: "Zaloguj się ponownie, aby to zmienić.",
      changeFailed: "Nie udało się zmienić wersji domyślnej.",
      setToast: "Ustawiono wersję domyślną",
      unpinnedToast: "Odpięto wersję domyślną",
      followsRule: "Znów obowiązuje reguła wyboru wersji domyślnej.",
      setTo: (ref) => `Ustawiono wersję domyślną: ${ref}.`,
      unpinned: "Odpięto wersję domyślną.",
      pinAs: (ref) => <>Przypnij {ref} jako domyślną</>,
      unpin: "Odepnij domyślną",
      backToAutomatic: "znów automatycznie",
    },
  },
);
