import { unitText } from "./unitText";
import type { Unit } from "./types";

/** The words of a unit; a liaison is drawn as a red tie between them. The
 *  space stays real text, so the accessible name is unchanged. */
export function Words({ unit }: { unit: Unit }) {
  if (unit.type !== "liaison_group") return <>{unitText(unit)}</>;
  return (
    <>
      {unit.words.map((word, i) => (
        <span key={i}>
          {i > 0 && <span className="tie"> </span>}
          {word}
        </span>
      ))}
    </>
  );
}
