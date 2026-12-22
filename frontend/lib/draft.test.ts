import { describe, expect, it } from "vitest";
import { currentTurn, pickSequence } from "./draft";

describe("snake draft order", () => {
  it("uses ally-first snake order", () => {
    expect(pickSequence("ally")).toEqual([
      "ally",
      "enemy",
      "enemy",
      "ally",
      "ally",
      "enemy",
    ]);
  });

  it("derives the current turn from pick counts", () => {
    expect(currentTurn(["MELODIE"], ["EDGAR"], "ally")).toBe("enemy");
    expect(currentTurn(["A", "B", "C"], ["D", "E", "F"], "ally")).toBeNull();
  });
});
