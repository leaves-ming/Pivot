import { readFileSync } from "node:fs";
import { describe, expect, test } from "vitest";

describe("evals page smoke", () => {
  test("keeps eval dataset, case, run, trend, and export controls wired", () => {
    const source = readFileSync(new URL("../../app/evals/page.tsx", import.meta.url), "utf8");

    expect(source).toContain("Eval System");
    expect(source).toContain("createEvalDataset");
    expect(source).toContain("createEvalCase");
    expect(source).toContain("listEvalTrends");
    expect(source).toContain("exportEvalRun");
  });
});
