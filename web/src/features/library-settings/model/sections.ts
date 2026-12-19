import type { SECTIONS } from "../constants";

/** A section by the id its form reports unsaved edits under. */
export type SectionId = (typeof SECTIONS)[number][1];
