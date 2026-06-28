import { readFileSync } from "node:fs";
import { describe, expect, test } from "vitest";

describe("delivery page smoke", () => {
  test("keeps template validation, apply, and smoke controls wired", () => {
    const source = readFileSync(new URL("../../app/delivery/page.tsx", import.meta.url), "utf8");

    expect(source).toContain("Customer Delivery");
    expect(source).toContain("validateDeliveryTemplate");
    expect(source).toContain("runDeliveryAction");
    expect(source).toContain("createDeliverySmokeRun");
  });
});
