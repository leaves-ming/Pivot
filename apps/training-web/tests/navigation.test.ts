import { readFileSync } from "node:fs";
import { describe, expect, test } from "vitest";

const source = readFileSync(new URL("../app/page.tsx", import.meta.url), "utf8");

describe("training navigation", () => {
  test("keeps the five employee workflow views", () => {
    expect(source).toContain('type ViewId = "tasks" | "ask" | "quiz" | "records" | "notifications"');
    expect(source).toContain("学习任务");
    expect(source).toContain("资料问答");
    expect(source).toContain("学习记录");
    expect(source).toContain("通知");
  });
});
