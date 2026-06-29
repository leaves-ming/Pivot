import { afterEach, describe, expect, test, vi } from "vitest";
import { apiRequest } from "./client";
import { requestHeaders, stubApiError, stubApiResponse } from "./test-support";

describe("shared admin api client", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  test("adds tenant and role headers", async () => {
    const fetchMock = stubApiResponse({ ok: true });

    await apiRequest("/api/admin/test");

    const headers = requestHeaders(fetchMock);
    expect(headers.get("x-pivot-tenant-id")).toBe("00000000-0000-0000-0000-000000000101");
    expect(headers.get("x-pivot-user-id")).toBe("00000000-0000-0000-0000-000000009001");
    expect(headers.get("x-pivot-role-codes")).toBe("customer_admin");
  });

  test("throws the error envelope message", async () => {
    stubApiError("permission denied", 403);

    await expect(apiRequest("/api/admin/test")).rejects.toThrow("permission denied");
  });
});
