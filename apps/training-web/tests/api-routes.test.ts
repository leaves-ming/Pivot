import { readFileSync } from "node:fs";
import { describe, expect, test } from "vitest";

const clientSource = readFileSync(new URL("../app/api-client.ts", import.meta.url), "utf8");
const pageSource = readFileSync(new URL("../app/page.tsx", import.meta.url), "utf8");

describe("training api routes", () => {
  test("keeps typed app, task, ask, feedback, citation, and quiz routes wired", () => {
    expect(clientSource).toContain('apiRequest<Workspace>("/api/training/app")');
    expect(clientSource).toContain("/api/training/tasks/${taskId}");
    expect(clientSource).toContain("/api/training/tasks/${taskId}/start");
    expect(clientSource).toContain("/api/training/tasks/${taskId}/ask");
    expect(clientSource).toContain("/api/training/tasks/${taskId}/rag-runs/${ragRunId}/feedback");
    expect(clientSource).toContain("/api/training/tasks/${taskId}/citations/click");
    expect(clientSource).toContain("/api/training/quiz-attempts/${attemptId}/submit");
  });

  test("keeps raw fetch out of the training page", () => {
    expect(pageSource).toContain("getTrainingWorkspace");
    expect(pageSource).not.toContain("fetch(");
  });
});
