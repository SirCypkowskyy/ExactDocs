import { defineMessages, plural } from "@/shared/lib/i18n";

const tryAgainInEn = (seconds: number | undefined) =>
  `Try again in ${seconds ? `${seconds} ${plural.en(seconds, { one: "second", other: "seconds" })}` : "a moment"}.`;

const tryAgainInPl = (seconds: number | undefined) =>
  seconds
    ? `Spróbuj ponownie za ${plural.pl(seconds, { one: "# sekundę", few: "# sekundy", many: "# sekund" })}.`
    : "Spróbuj ponownie za chwilę.";

/** Why the add form refuses something, or the server does. */
export const refusalMessages = defineMessages(
  {
    errors: {
      urlEmpty: "Paste the address of a git repository.",
      urlTooLong: "That address is too long. Addresses can be up to 2048 characters.",
      urlSpaces: "An address has no spaces. Paste it again.",
      urlCredentials:
        "Remove the username and password from the address. For a private repository, give its token under “This repository is private”.",
      urlScheme:
        "That isn't a repository address yet. Start with https://, like https://github.com/SirCypkowskyy/acme-payments.",
      libraryIdForm: "Use the form /owner/repo, like /acme/payments.",
      sessionEnded: "Your session ended.",
      signIn: "Sign in",
      noAdmin: "This server has no admin yet.",
      setUp: "Set it up",
      forbidden: "Your account isn't allowed to add libraries.",
      /** Said before why, when the reason is not one of these. */
      checkFailed: "Couldn't check the repository.",
      previewFailed: "Couldn't preview the files.",
      addFailed: "Couldn't add the library.",
      invalidUrl:
        "That doesn't look like a git repository address. Try https://github.com/owner/repo.",
      notARepository:
        "No git repository there. Check the address; a private repository looks the same.",
      authRequired:
        "That repository asks for a login. If it is private, give a token or deploy key that can read it.",
      authRequiredOrApp:
        "That repository asks for a login. If it is private, read it with the GitHub App, or give an access token.",
      unreachable: "Couldn't reach that address. Check it, and that the server can get online.",
      noGit: "The server has no git installed, so it can't read repositories.",
      idTakenBy: (id: string) => `A library with this repository's ID, ${id}, already exists.`,
      idTakenByRepository: "A library with this repository's ID already exists.",
      busyReading: (seconds: number | undefined) =>
        `The server is busy reading other repositories, so it couldn't read this one's context7.json. ${tryAgainInEn(seconds)}`,
      busyPreviewing: (seconds: number | undefined) =>
        `The server is busy previewing other repositories. ${tryAgainInEn(seconds)}`,
      idTaken: "That ID is already used by another library. Choose another.",
      unknownRef: (ref: string) => `This repository has no branch, tag or commit “${ref}”.`,
      noDefaultBranch: "This repository has no default branch. Choose a tag or a branch.",
      ambiguousRef: (ref: string) =>
        `“${ref}” starts more than one commit. Type more characters of the SHA.`,
      invalidPath:
        "One of the paths isn't valid. Use folders, files or globs like docs/ or docs/**/*.md.",
      invalidTag: (hint: string) => `A tag isn't valid. ${hint}`,
      noArticles:
        "No documentation files match these paths. Widen them, or clear them to take every .md, .mdx, .rst, .adoc and .sgml file.",
      refused: "Check the form and try again. The server refused something in it.",
      importing: "Already being imported.",
      versionExists: "Already a version of this library.",
      sameCommitAs: (version: string) => `Same commit as version ${version}, already imported.`,
      sameCommit: "Same commit as a version already imported.",
    },
  },
  {
    errors: {
      urlEmpty: "Wklej adres repozytorium git.",
      urlTooLong: "Ten adres jest za długi. Adres może mieć najwyżej 2048 znaków.",
      urlSpaces: "Adres nie może zawierać spacji. Wklej go ponownie.",
      urlCredentials:
        "Usuń z adresu nazwę użytkownika i hasło. W przypadku prywatnego repozytorium podaj jego token w sekcji „To repozytorium jest prywatne”.",
      urlScheme:
        "To jeszcze nie jest adres repozytorium. Zacznij od https://, np. https://github.com/SirCypkowskyy/acme-payments.",
      libraryIdForm: "Użyj postaci /owner/repo, np. /acme/payments.",
      sessionEnded: "Twoja sesja wygasła.",
      signIn: "Zaloguj się",
      noAdmin: "Ten serwer nie ma jeszcze administratora.",
      setUp: "Skonfiguruj go",
      forbidden: "Twoje konto nie ma uprawnień do dodawania bibliotek.",
      checkFailed: "Nie udało się sprawdzić repozytorium.",
      previewFailed: "Nie udało się pokazać podglądu plików.",
      addFailed: "Nie udało się dodać biblioteki.",
      invalidUrl:
        "To nie wygląda na adres repozytorium git. Spróbuj https://github.com/owner/repo.",
      notARepository:
        "Pod tym adresem nie ma repozytorium git. Sprawdź adres; prywatne repozytorium wygląda tak samo.",
      authRequired:
        "To repozytorium wymaga logowania. Jeśli jest prywatne, podaj token lub klucz wdrożeniowy z prawem odczytu.",
      authRequiredOrApp:
        "To repozytorium wymaga logowania. Jeśli jest prywatne, odczytaj je za pomocą aplikacji GitHub App albo podaj token dostępu.",
      unreachable:
        "Nie udało się połączyć z tym adresem. Sprawdź go oraz to, czy serwer ma dostęp do internetu.",
      noGit: "Na serwerze nie zainstalowano gita, więc nie może on odczytywać repozytoriów.",
      idTakenBy: (id) => `Biblioteka o identyfikatorze tego repozytorium, ${id}, już istnieje.`,
      idTakenByRepository: "Biblioteka o identyfikatorze tego repozytorium już istnieje.",
      busyReading: (seconds) =>
        `Serwer jest zajęty odczytywaniem innych repozytoriów, więc nie mógł odczytać pliku context7.json tego repozytorium. ${tryAgainInPl(seconds)}`,
      busyPreviewing: (seconds) =>
        `Serwer jest zajęty tworzeniem podglądów innych repozytoriów. ${tryAgainInPl(seconds)}`,
      idTaken: "Ten identyfikator jest już używany przez inną bibliotekę. Wybierz inny.",
      unknownRef: (ref) => `To repozytorium nie ma gałęzi, tagu ani commita „${ref}”.`,
      noDefaultBranch: "To repozytorium nie ma domyślnej gałęzi. Wybierz tag lub gałąź.",
      ambiguousRef: (ref) =>
        `Od „${ref}” zaczyna się więcej niż jeden commit. Wpisz więcej znaków SHA.`,
      invalidPath:
        "Jedna ze ścieżek jest nieprawidłowa. Użyj folderów, plików lub wzorców glob, np. docs/ lub docs/**/*.md.",
      invalidTag: (hint) => `Tag jest nieprawidłowy. ${hint}`,
      noArticles:
        "Żaden plik dokumentacji nie pasuje do tych ścieżek. Poszerz je albo wyczyść, aby objąć wszystkie pliki .md, .mdx, .rst, .adoc i .sgml.",
      refused: "Sprawdź formularz i spróbuj ponownie. Serwer odrzucił część danych.",
      importing: "Ta wersja jest już importowana.",
      versionExists: "To już jest wersja tej biblioteki.",
      sameCommitAs: (version) => `Ten sam commit co wersja ${version}, już zaimportowana.`,
      sameCommit: "Ten sam commit co już zaimportowana wersja.",
    },
  },
);
