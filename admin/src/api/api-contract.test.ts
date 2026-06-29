import { afterEach, describe, expect, test, vi } from "vitest";
import { runDeliveryAction } from "./delivery";
import { getProductionReadiness } from "./production";
import { uploadKnowledgeDocument } from "./knowledge";
import { captureTraceBundle, createEvalCapture, createTraceReplay } from "./traces";
import {
  cancelProviderCallLease,
  expireStaleProviderCallLeases,
  listProviderCallLeases
} from "./agents";

const API_URL = "http://127.0.0.1:8080";

describe("admin api clients", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  test("production readiness uses the shared tenant headers", async () => {
    const fetchMock = vi.fn(async (_input: RequestInfo | URL, _init?: RequestInit) =>
      new Response(JSON.stringify({ data: { status: "ready", checks: [] } }), { status: 200 })
    );
    vi.stubGlobal("fetch", fetchMock);

    await getProductionReadiness();

    expect(fetchMock).toHaveBeenCalledWith(
      `${API_URL}/api/admin/production/readiness`,
      expect.objectContaining({ headers: expect.any(Headers) })
    );
    const headers = fetchMock.mock.calls[0]?.[1]?.headers as Headers;
    expect(headers.get("x-pivot-tenant-id")).toBe("00000000-0000-0000-0000-000000000101");
    expect(headers.get("x-pivot-user-id")).toBe("00000000-0000-0000-0000-000000009001");
    expect(headers.get("x-pivot-role-codes")).toBe("customer_admin");
  });

  test("delivery actions use the template action route", async () => {
    const fetchMock = vi.fn(async (_input: RequestInfo | URL, _init?: RequestInit) =>
      new Response(JSON.stringify({ data: { apply: { status: "planned" } } }), { status: 200 })
    );
    vi.stubGlobal("fetch", fetchMock);

    await runDeliveryAction("template-1", "dry-run", {
      create_tenant: false,
      target_tenant_code: null,
      target_tenant_name: null,
      overrides: {
        secrets: [],
        identity_providers: [],
        knowledge_imports: []
      }
    });

    expect(fetchMock).toHaveBeenCalledWith(
      `${API_URL}/api/admin/delivery/templates/template-1/dry-run`,
      expect.objectContaining({ method: "POST" })
    );
  });

  test("multipart uploads do not force a json content type", async () => {
    const fetchMock = vi.fn(async (_input: RequestInfo | URL, _init?: RequestInit) =>
      new Response(JSON.stringify({ data: { parse_job: { id: "job-1", status: "queued" } } }), {
        status: 200
      })
    );
    vi.stubGlobal("fetch", fetchMock);

    await uploadKnowledgeDocument(new FormData());

    const headers = fetchMock.mock.calls[0]?.[1]?.headers as Headers;
    expect(headers.get("content-type")).toBeNull();
  });

  test("trace bundle clients use the run graph routes", async () => {
    const fetchMock = vi.fn(async (_input: RequestInfo | URL, _init?: RequestInit) =>
      new Response(JSON.stringify({ data: { id: "trace-1" } }), { status: 200 })
    );
    vi.stubGlobal("fetch", fetchMock);

    await captureTraceBundle("run-1");
    await createTraceReplay("bundle-1", { config: { mode: "deterministic" } });
    await createEvalCapture("bundle-1", { capture_type: "regression" });

    expect(fetchMock).toHaveBeenNthCalledWith(
      1,
      `${API_URL}/api/admin/runs/run-1/trace-bundle`,
      expect.objectContaining({ method: "POST" })
    );
    expect(fetchMock).toHaveBeenNthCalledWith(
      2,
      `${API_URL}/api/admin/runs/trace-bundles/bundle-1/replays`,
      expect.objectContaining({ method: "POST" })
    );
    expect(fetchMock).toHaveBeenNthCalledWith(
      3,
      `${API_URL}/api/admin/runs/trace-bundles/bundle-1/eval-captures`,
      expect.objectContaining({ method: "POST" })
    );
  });

  test("provider call lease clients use the agent runtime routes", async () => {
    const fetchMock = vi.fn(async (_input: RequestInfo | URL, _init?: RequestInit) =>
      new Response(JSON.stringify({ data: { lease: { id: "lease-1" }, expired_count: 1 } }), { status: 200 })
    );
    vi.stubGlobal("fetch", fetchMock);

    await listProviderCallLeases();
    await expireStaleProviderCallLeases();
    await cancelProviderCallLease("lease-1");

    expect(fetchMock).toHaveBeenNthCalledWith(
      1,
      `${API_URL}/api/admin/agents/provider-call-leases`,
      expect.objectContaining({ cache: "no-store" })
    );
    expect(fetchMock).toHaveBeenNthCalledWith(
      2,
      `${API_URL}/api/admin/agents/provider-call-leases/expire-stale`,
      expect.objectContaining({ method: "POST" })
    );
    expect(fetchMock).toHaveBeenNthCalledWith(
      3,
      `${API_URL}/api/admin/agents/provider-call-leases/lease-1/cancel`,
      expect.objectContaining({ method: "POST" })
    );
  });
});
