import { readFileSync } from "node:fs";
import { describe, expect, test } from "vitest";

const pageSource = readFileSync(new URL("../app/page.tsx", import.meta.url), "utf8");
const clientSource = readFileSync(new URL("../app/api-client.ts", import.meta.url), "utf8");

describe("training ask flow", () => {
  test("keeps RAG answer, citation feedback, and citation click tracking", () => {
    expect(clientSource).toContain("TrainingAskResponse");
    expect(clientSource).toContain("rag-runs/${ragRunId}/feedback");
    expect(clientSource).toContain("citations/click");
    expect(pageSource).toContain("citation_issue");
    expect(pageSource).toContain("answer?.citations.map");
  });
});
