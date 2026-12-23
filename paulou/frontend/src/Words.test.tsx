import { render } from "@testing-library/react";
import type { Unit } from "./types";
import { unitText } from "./unitText";
import { Words } from "./Words";

const unit = (type: Unit["type"], words: string[]): Unit => ({
  id: "u", type, words, phonemes: [], ipa: "", liaison_consonant: null, scoring_focus: "",
});

describe("unitText", () => {
  it("writes an elision without a space and other groups with one", () => {
    expect(unitText(unit("elision_group", ["l'", "ami"]))).toBe("l'ami");
    expect(unitText(unit("liaison_group", ["les", "amis"]))).toBe("les amis");
  });
});

describe("Words", () => {
  it("draws a tie only for a liaison and keeps the readable text", () => {
    const { container, rerender } = render(<Words unit={unit("liaison_group", ["les", "amis"])} />);
    expect(container.querySelectorAll(".tie")).toHaveLength(1);
    expect(container.textContent).toBe("les amis");
    rerender(<Words unit={unit("elision_group", ["l'", "ami"])} />);
    expect(container.querySelector(".tie")).toBeNull();
    expect(container.textContent).toBe("l'ami");
  });
});
