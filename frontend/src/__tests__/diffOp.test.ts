import { describe, expect, it } from "vitest";
import { applyTextOp, computeTextDiff } from "../diffOp";

describe("diffOp", () => {
  it("computes minimal insert and delete ops", () => {
    expect(computeTextDiff("hello", "hello")).toEqual([]);
    expect(computeTextDiff("hello", "hello world")).toEqual([
      { op_type: "insert", pos: 5, text: " world" },
    ]);
    expect(computeTextDiff("hello world", "hello")).toEqual([
      { op_type: "delete", pos: 5, length: 6 },
    ]);
    expect(computeTextDiff("cat", "cut")).toEqual([
      { op_type: "delete", pos: 1, length: 1 },
      { op_type: "insert", pos: 1, text: "u" },
    ]);
  });

  it("applies remote operations accurately", () => {
    const afterIns = applyTextOp("hello", { op_type: "insert", pos: 5, text: "!" });
    expect(afterIns).toBe("hello!");
    const afterDel = applyTextOp("hello!", { op_type: "delete", pos: 1, length: 4 });
    expect(afterDel).toBe("h!");
  });
});
