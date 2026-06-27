import { readFileSync } from "node:fs";
import { describe, expect, test } from "vitest";

const source = readFileSync(new URL("../app/page.tsx", import.meta.url), "utf8");

describe("training metrics and citations", () => {
  test("keeps KPI strip and citation evidence display", () => {
    expect(source).toContain("待学习");
    expect(source).toContain("待测验");
    expect(source).toContain("问答次数");
    expect(source).toContain("trace-line");
    expect(source).toContain("answer.trace_id");
  });
});
