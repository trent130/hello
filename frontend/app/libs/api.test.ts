import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

type FetchArgs = [input: RequestInfo | URL, init?: RequestInit];

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

function mockFetchSequence(responses: Array<Response | (() => Response)>) {
  const calls: FetchArgs[] = [];
  const mock = vi.fn(async (...args: FetchArgs) => {
    calls.push(args);
    const next = responses.shift();
    if (!next) throw new Error(`Unexpected fetch call: ${String(args[0])}`);
    return typeof next === "function" ? next() : next;
  });
  vi.stubGlobal("fetch", mock);
  return { mock, calls };
}

async function loadApi() {
  return import("./api");
}

describe("apiFetch", () => {
  beforeEach(() => {
    vi.resetModules();
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    vi.unstubAllEnvs();
  });

  it("flattens DRF field errors into the ApiError message", async () => {
    mockFetchSequence([
      jsonResponse({ csrfToken: "token-1" }),
      jsonResponse({ non_field_errors: ["Invalid email or password"] }, 400),
    ]);
    const { apiClient } = await loadApi();

    await expect(
      apiClient.post("/user/api/v1/auth/login/", { body: { email: "a@example.com", password: "wrong" } })
    ).rejects.toMatchObject({
      name: "ApiError",
      message: "Invalid email or password",
      status: 400,
    });
  });

  it("prefixes the field name for field-specific errors", async () => {
    mockFetchSequence([
      jsonResponse({ csrfToken: "token-1" }),
      jsonResponse({ email: ["Enter a valid email address."] }, 400),
    ]);
    const { apiClient } = await loadApi();

    await expect(
      apiClient.post("/user/api/v1/auth/register/", { body: { email: "nope" } })
    ).rejects.toMatchObject({ message: "email: Enter a valid email address." });
  });

  it("sends the CSRF token from the token endpoint on unsafe requests", async () => {
    const { calls } = mockFetchSequence([
      jsonResponse({ csrfToken: "token-1" }),
      jsonResponse({ ok: true }, 201),
    ]);
    const { apiClient } = await loadApi();

    await apiClient.post("/api/v1/listings/", { body: { title: "A house" } });

    const headers = calls[1][1]?.headers as Record<string, string>;
    expect(headers["X-CSRFToken"]).toBe("token-1");
  });

  it("refreshes once on a 401 and retries the original request", async () => {
    const { calls } = mockFetchSequence([
      jsonResponse({ detail: "Unauthorized" }, 401),
      jsonResponse({ csrfToken: "token-2" }),
      jsonResponse({}, 200),
      jsonResponse({ results: [] }, 200),
    ]);
    const { apiClient } = await loadApi();

    await expect(apiClient.get("/api/v1/listings/")).resolves.toEqual({ results: [] });
    expect(calls).toHaveLength(4);
    expect(String(calls[2][0])).toContain("/user/api/v1/auth/refresh/");
  });

  it("single-flights concurrent refreshes", async () => {
    const { calls } = mockFetchSequence([
      jsonResponse({ detail: "Unauthorized" }, 401),
      jsonResponse({ detail: "Unauthorized" }, 401),
      jsonResponse({ csrfToken: "token-2" }),
      jsonResponse({}, 200),
      jsonResponse({ page: 1 }, 200),
      jsonResponse({ page: 2 }, 200),
    ]);
    const { apiClient } = await loadApi();

    await Promise.all([apiClient.get("/api/v1/listings/"), apiClient.get("/api/v1/favorites/")]);

    const refreshCalls = calls.filter(([input]) => String(input).includes("/auth/refresh/"));
    expect(refreshCalls).toHaveLength(1);
  });

  it("throws an ApiError when a success response has a malformed body", async () => {
    mockFetchSequence([new Response("<html>not json</html>", { status: 200 })]);
    const { apiClient, ApiError } = await loadApi();

    await expect(apiClient.get("/api/v1/listings/")).rejects.toBeInstanceOf(ApiError);
  });

  it("omits credentials when authenticated is false", async () => {
    const { calls } = mockFetchSequence([jsonResponse({ results: [] })]);
    const { apiClient } = await loadApi();

    await apiClient.get("/api/v1/listings/", { authenticated: false });

    expect(calls[0][1]?.credentials).toBe("omit");
  });

  it("does not send a JSON Content-Type on bodyless GET requests", async () => {
    const { calls } = mockFetchSequence([jsonResponse({ results: [] })]);
    const { apiClient } = await loadApi();

    await apiClient.get("/api/v1/listings/");

    const headers = calls[0][1]?.headers as Record<string, string>;
    expect(headers["Content-Type"]).toBeUndefined();
  });

  it("follows every page when fetching a paginated collection", async () => {
    const { calls } = mockFetchSequence([
      jsonResponse({ count: 3, next: "http://api/next", previous: null, results: [{ id: 1 }, { id: 2 }] }),
      jsonResponse({ count: 3, next: null, previous: null, results: [{ id: 3 }] }),
    ]);
    const { fetchAllPages } = await loadApi();

    await expect(fetchAllPages<{ id: number }>("/api/v1/favorites/")).resolves.toEqual([
      { id: 1 },
      { id: 2 },
      { id: 3 },
    ]);
    expect(String(calls[1][0])).toContain("page=2");
  });

  it("preserves the endpoint path, including its trailing slash, when building a direct URL", async () => {
    vi.stubEnv("NEXT_PUBLIC_API_BASE_URL", "http://api.test");
    const { resolveApiUrl } = await loadApi();

    expect(resolveApiUrl("/user/get_csrf_token/")).toBe("http://api.test/user/get_csrf_token/");
  });

  it("prefixes the same-origin proxy in the browser without normalizing the path", async () => {
    vi.stubGlobal("window", {});
    const { resolveApiUrl } = await loadApi();

    expect(resolveApiUrl("/user/get_csrf_token/")).toBe("/django/user/get_csrf_token/");
  });

  it("uses the backend refresh path (not /django) so the path-scoped refresh cookie is sent", async () => {
    vi.stubGlobal("window", {});
    const { resolveRefreshUrl } = await loadApi();

    expect(resolveRefreshUrl()).toBe("/user/api/v1/auth/refresh/");
  });

  it("uses the direct origin for refresh outside the browser", async () => {
    vi.stubEnv("NEXT_PUBLIC_API_BASE_URL", "http://api.test");
    const { resolveRefreshUrl } = await loadApi();

    expect(resolveRefreshUrl()).toBe("http://api.test/user/api/v1/auth/refresh/");
  });
});
