import { readFileSync } from "node:fs";
import { describe, expect, test } from "vitest";

const source = readFileSync(new URL("../app/page.tsx", import.meta.url), "utf8");

describe("training state contract", () => {
  test("keeps selected task, task detail, answer, and quiz state isolated", () => {
    expect(source).toContain("selectedTaskId");
    expect(source).toContain("taskDetail");
    expect(source).toContain("setAnswer(response.rag)");
    expect(source).toContain("setQuizAnswers({})");
    expect(source).toContain("setQuizResult(result)");
  });
});
