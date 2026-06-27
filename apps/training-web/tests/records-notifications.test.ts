import { readFileSync } from "node:fs";
import { describe, expect, test } from "vitest";

const source = readFileSync(new URL("../app/page.tsx", import.meta.url), "utf8");

describe("training records and notifications", () => {
  test("keeps learning records and notification panels", () => {
    expect(source).toContain("LearningRecord");
    expect(source).toContain("NotificationStatus");
    expect(source).toContain("RecordsPanel");
    expect(source).toContain("NotificationsPanel");
    expect(source).toContain("workspace?.notifications");
  });
});
