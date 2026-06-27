import { readFileSync } from "node:fs";
import { describe, expect, test } from "vitest";

const source = readFileSync(new URL("../app/page.tsx", import.meta.url), "utf8");

describe("agent workspace approval flow", () => {
  test("keeps approval request rendering and approve/reject actions", () => {
    expect(source).toContain("ApprovalRequest");
    expect(source).toContain("approval.tool_code");
    expect(source).toContain("resume_token: approval.resume_token");
    expect(source).toContain("Reject");
    expect(source).toContain("Approve");
  });
});
