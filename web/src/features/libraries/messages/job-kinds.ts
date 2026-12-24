import { defineMessages, formatNumber, plural } from "@/shared/lib/i18n";

/**
 * What one kind of job says about itself. An import counts files; re-processing, re-chunking and
 * re-tagging a library count versions. `skipped` is a label ("12", "1000+"), `total` null when the
 * job has not counted yet.
 */
type JobKindMessages = {
  queued: string;
  running: string;
  finished: (done: number, skipped: string) => string;
  failed: (error: string | null) => string;
  cancelled: string;
  meter: (id: string) => string;
  progress: (done: number, total: number) => string;
  starting: string;
  doneCount: (done: number, skipped: string) => string;
  cancelledAfter: (by: string | null, done: number, total: number | null) => string;
  stoppedAfter: (done: number, total: number | null) => string;
  triedAll: (total: number) => string;
};

function enKind(w: {
  unit: "file" | "version";
  /** “Import”, “Re-processing”: the start of each phase sentence. */
  noun: string;
  /** “Importing.”: the sentence while it runs. */
  running: string;
  /** “imported”: what a counted item is once done. */
  done: string;
}): JobKindMessages {
  const units = (n: number) => plural.en(n, { one: `# ${w.unit}`, other: `# ${w.unit}s` });
  const after = (done: number, total: number | null) =>
    total !== null ? `${formatNumber(done, "en")} of ${units(total)}` : units(done);
  return {
    queued: `${w.noun} queued.`,
    running: w.running,
    finished: (done, skipped) =>
      w.unit === "file"
        ? `${w.noun} finished. ${units(done)} ${w.done}, ${skipped} skipped.`
        : `${w.noun} finished. ${units(done)} ${w.done}.`,
    failed: (error) => `${w.noun} failed. ${error ?? ""}`.trim(),
    cancelled: `${w.noun} cancelled.`,
    meter: (id) => `${w.noun} progress for ${id}`,
    progress: (done, total) => after(done, total),
    starting: w.unit === "file" ? "Reading the repository" : "Starting",
    doneCount: (done, skipped) =>
      `${units(done)} ${w.done}${w.unit === "file" && skipped !== "0" ? `, ${skipped} skipped` : ""}`,
    cancelledAfter: (by, done, total) =>
      `Cancelled${by ? ` by ${by}` : ""} after ${after(done, total)}`,
    stoppedAfter: (done, total) => `Stopped after ${after(done, total)}`,
    triedAll: (total) => `Failed: all ${units(total)} tried, not every one could be ${w.done}`,
  };
}

const plFiles = {
  /** Mianownik i biernik: 1 plik, 2 pliki, 5 plików. */
  acc: (n: number) => plural.pl(n, { one: "# plik", few: "# pliki", many: "# plików" }),
  /** Dopełniacz: z 1 pliku, z 2 plików. */
  gen: (n: number) => plural.pl(n, { one: "# pliku", few: "# plików", many: "# plików" }),
};

const plVersions = {
  acc: (n: number) => plural.pl(n, { one: "# wersję", few: "# wersje", many: "# wersji" }),
  gen: (n: number) => plural.pl(n, { one: "# wersji", few: "# wersji", many: "# wersji" }),
};

function plKind(w: {
  unit: "file" | "version";
  queued: string;
  running: string;
  /** „Import zakończony.” */
  finished: string;
  /** „Import nieudany.” */
  failed: string;
  cancelled: string;
  /** „Postęp importu” */
  meter: string;
  /** „Zaimportowano”: przed liczbą ukończonych. */
  did: string;
  /** „zaimportować”: czego nie udało się zrobić z każdą wersją. */
  infinitive: string;
}): JobKindMessages {
  const units = w.unit === "file" ? plFiles : plVersions;
  const after = (done: number, total: number | null) =>
    total !== null ? `${formatNumber(done, "pl")} z ${units.gen(total)}` : units.gen(done);
  const doneCount = (done: number, skipped: string) =>
    `${w.did} ${units.acc(done)}${w.unit === "file" && skipped !== "0" ? `, pominięto ${skipped}` : ""}`;
  return {
    queued: w.queued,
    running: w.running,
    finished: (done, skipped) =>
      w.unit === "file"
        ? `${w.finished} ${w.did} ${units.acc(done)}, pominięto ${skipped}.`
        : `${w.finished} ${w.did} ${units.acc(done)}.`,
    failed: (error) => `${w.failed} ${error ?? ""}`.trim(),
    cancelled: w.cancelled,
    meter: (id) => `${w.meter} ${id}`,
    progress: (done, total) => `${formatNumber(done, "pl")} z ${units.gen(total)}`,
    starting: w.unit === "file" ? "Odczytywanie repozytorium" : "Uruchamianie",
    doneCount,
    cancelledAfter: (by, done, total) =>
      `Anulowano${by ? ` przez użytkownika ${by}` : ""} po przetworzeniu ${after(done, total)}`,
    stoppedAfter: (done, total) => `Zatrzymano po przetworzeniu ${after(done, total)}`,
    triedAll: (total) =>
      `Błąd: próbowano wszystkich ${units.gen(total)}, ${w.unit === "file" ? "nie każdy" : "nie każdą"} udało się ${w.infinitive}`,
  };
}

/** What each kind of job says about itself, by the API's name of the kind. */
export const jobKindMessages = defineMessages(
  {
    kinds: {
      import: enKind({ unit: "file", noun: "Import", running: "Importing.", done: "imported" }),
      reprocess: enKind({
        unit: "version",
        noun: "Re-processing",
        running: "Re-processing.",
        done: "re-processed",
      }),
      rechunk: enKind({
        unit: "version",
        noun: "Re-chunking",
        running: "Re-chunking.",
        done: "re-chunked",
      }),
      retag: enKind({
        unit: "version",
        noun: "Re-tagging",
        running: "Re-tagging.",
        done: "re-tagged",
      }),
    },
  },
  {
    kinds: {
      import: plKind({
        unit: "file",
        queued: "Import w kolejce.",
        running: "Trwa import.",
        finished: "Import zakończony.",
        failed: "Import nieudany.",
        cancelled: "Import anulowany.",
        meter: "Postęp importu",
        did: "Zaimportowano",
        infinitive: "zaimportować",
      }),
      reprocess: plKind({
        unit: "version",
        queued: "Ponowne przetwarzanie w kolejce.",
        running: "Trwa ponowne przetwarzanie.",
        finished: "Ponowne przetwarzanie zakończone.",
        failed: "Ponowne przetwarzanie nieudane.",
        cancelled: "Ponowne przetwarzanie anulowane.",
        meter: "Postęp ponownego przetwarzania",
        did: "Ponownie przetworzono",
        infinitive: "ponownie przetworzyć",
      }),
      rechunk: plKind({
        unit: "version",
        queued: "Ponowny podział na fragmenty w kolejce.",
        running: "Trwa ponowny podział na fragmenty.",
        finished: "Ponowny podział na fragmenty zakończony.",
        failed: "Ponowny podział na fragmenty nieudany.",
        cancelled: "Ponowny podział na fragmenty anulowany.",
        meter: "Postęp ponownego podziału na fragmenty",
        did: "Ponownie podzielono na fragmenty",
        infinitive: "ponownie podzielić na fragmenty",
      }),
      retag: plKind({
        unit: "version",
        queued: "Ponowne tagowanie w kolejce.",
        running: "Trwa ponowne tagowanie.",
        finished: "Ponowne tagowanie zakończone.",
        failed: "Ponowne tagowanie nieudane.",
        cancelled: "Ponowne tagowanie anulowane.",
        meter: "Postęp ponownego tagowania",
        did: "Ponownie otagowano",
        infinitive: "ponownie otagować",
      }),
    },
  },
);
