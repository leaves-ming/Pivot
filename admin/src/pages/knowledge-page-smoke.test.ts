import { readFileSync } from "node:fs";
import { describe, expect, test } from "vitest";

describe("knowledge page smoke", () => {
  test("keeps dataset, upload, retrieval, and vector controls wired", () => {
    const source = readFileSync(new URL("../../app/knowledge/page.tsx", import.meta.url), "utf8");

    expect(source).toContain('title="Knowledge"');
    expect(source).toContain("uploadKnowledgeDocument");
    expect(source).toContain("runKnowledgeRetrievalTest");
    expect(source).toContain("listKnowledgeVectorCollections");
  });
});
