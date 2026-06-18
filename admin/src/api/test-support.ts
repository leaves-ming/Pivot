import { expect, vi } from "vitest";

export const API_URL = "http://127.0.0.1:8080";

export function stubApiResponse(data: unknown, status = 200) {
  const fetchMock = vi.fn(async () =>
    new Response(JSON.stringify({ data }), {
      status
    })
  );
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

export function stubApiError(message: string, status = 500) {
  const fetchMock = vi.fn(async () =>
    new Response(JSON.stringify({ error: { code: "test_error", message } }), {
      status
    })
  );
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

export function expectCall(
  fetchMock: ReturnType<typeof vi.fn>,
  callIndex: number,
  path: string,
  init: Partial<RequestInit> = {}
) {
  expect(fetchMock).toHaveBeenNthCalledWith(
    callIndex,
    `${API_URL}${path}`,
    expect.objectContaining(init)
  );
}

export function requestHeaders(fetchMock: ReturnType<typeof vi.fn>, callIndex = 0) {
  return fetchMock.mock.calls[callIndex]?.[1]?.headers as Headers;
}
