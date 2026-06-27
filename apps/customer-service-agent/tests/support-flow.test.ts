import { readFileSync } from "node:fs";
import { describe, expect, test } from "vitest";

const source = readFileSync(new URL("../app/page.tsx", import.meta.url), "utf8");

describe("customer service agent demo", () => {
  test("keeps ticket context, support reply intent, and knowledge tool binding", () => {
    expect(source).toContain("type Ticket");
    expect(source).toContain("support_reply");
    expect(source).toContain("knowledge_retrieval");
    expect(source).toContain("supportPrompt");
    expect(source).toContain("NEXT_PUBLIC_API_BASE_URL");
  });
});
