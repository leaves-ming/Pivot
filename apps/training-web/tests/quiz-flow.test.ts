import { readFileSync } from "node:fs";
import { describe, expect, test } from "vitest";

const pageSource = readFileSync(new URL("../app/page.tsx", import.meta.url), "utf8");
const clientSource = readFileSync(new URL("../app/api-client.ts", import.meta.url), "utf8");

describe("training quiz flow", () => {
  test("keeps attempt, generation, submission, and weak point handling", () => {
    expect(clientSource).toContain("/quiz/attempts");
    expect(clientSource).toContain("/quiz/generate");
    expect(clientSource).toContain("/api/training/quiz-attempts/${attemptId}/submit");
    expect(clientSource).toContain("weak_points");
    expect(pageSource).toContain("onUpdateAnswer");
  });
});
