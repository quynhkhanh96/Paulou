import type { Unit } from "./types";

/** A unit as it is written in French: no space after an elided word ("l'ami"). */
export const unitText = (unit: Pick<Unit, "words">): string => unit.words.join(" ").replace(/(['\u2019]) /g, "$1");
