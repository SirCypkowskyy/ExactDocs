/** Focus goes to the first mistake, in the order the form reads. */
export function firstMistake(form: { id?: string | undefined; paths?: string | undefined }) {
  const target =
    (form.id && "library-id") ||
    (form.paths && "include") ||
    document.querySelector<HTMLElement>("[data-rules] [aria-invalid=true]")?.id ||
    "add-rule";
  return document.getElementById(target);
}
