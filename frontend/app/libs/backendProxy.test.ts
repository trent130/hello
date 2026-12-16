import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { NextRequest } from "next/server";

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

async function loadProxy() {
  const { proxyToBackend } = await import("./backendProxy");
  return proxyToBackend;
}

function makeRequest(
  url: string,
  init?: { method?: string; headers?: HeadersInit; nextUrl?: string }
): NextRequest {
  const headers = new Headers(init?.headers);
  if (!headers.has("host")) headers.set("host", new URL(url).host);
  return {
    method: init?.method ?? "GET",
    nextUrl: new URL(init?.nextUrl ?? url),
    headers,
    arrayBuffer: async () => new ArrayBuffer(0),
  } as unknown as NextRequest;
}

describe("proxyToBackend", () => {
  beforeEach(() => {
    vi.resetModules();
    vi.stubEnv("NEXT_PUBLIC_API_BASE_URL", "http://127.0.0.1:8000");
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    vi.unstubAllEnvs();
  });

  it("passes an off-origin redirect through instead of following it", async () => {
    const { calls } = mockFetchSequence([
      new Response(null, { status: 302, headers: { location: "http://127.0.0.1:9999/landed" } }),
    ]);
    const proxyToBackend = await loadProxy();

    const response = await proxyToBackend(makeRequest("http://localhost:3458/django/user/get_csrf_token/"));

    expect(response.status).toBe(302);
    expect(calls).toHaveLength(1);
    expect(String(calls[0][0])).toBe("http://127.0.0.1:8000/user/get_csrf_token/");
  });

  it("follows a redirect that stays on the backend origin", async () => {
    const { calls } = mockFetchSequence([
      new Response(null, { status: 301, headers: { location: "http://127.0.0.1:8000/user/get_csrf_token/" } }),
      jsonResponse({ csrfToken: "abc" }),
    ]);
    const proxyToBackend = await loadProxy();

    const response = await proxyToBackend(makeRequest("http://localhost:3458/django/user/get_csrf_token"));

    expect(response.status).toBe(200);
    expect(await response.json()).toEqual({ csrfToken: "abc" });
    expect(String(calls[1][0])).toBe("http://127.0.0.1:8000/user/get_csrf_token/");
  });

  it("returns 502 with a JSON body when the backend is unreachable", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => {
      throw new TypeError("fetch failed");
    }));
    const proxyToBackend = await loadProxy();

    const response = await proxyToBackend(makeRequest("http://localhost:3458/django/user/get_csrf_token/"));

    expect(response.status).toBe(502);
    expect(await response.json()).toEqual({ detail: "The backend is not reachable." });
  });

  it("does not forward client-supplied forwarding headers", async () => {
    const { calls } = mockFetchSequence([jsonResponse({ ok: true })]);
    const proxyToBackend = await loadProxy();

    await proxyToBackend(
      makeRequest("http://localhost:3458/django/user/get_csrf_token/", {
        headers: {
          forwarded: "for=203.0.113.7;proto=https",
          "x-forwarded-for": "203.0.113.7",
          "x-forwarded-host": "evil.example",
          "x-forwarded-proto": "https",
          "x-real-ip": "203.0.113.7",
          "x-keep": "yes",
        },
      })
    );

    const forwarded = calls[0][1]?.headers as Headers;
    for (const header of [
      "forwarded",
      "x-forwarded-for",
      "x-forwarded-host",
      "x-forwarded-proto",
      "x-real-ip",
    ]) {
      expect(forwarded.get(header)).toBeNull();
    }
    expect(forwarded.get("x-keep")).toBe("yes");
  });

  it("rewrites a same-origin Origin and Referer to the API origin", async () => {
    const { calls } = mockFetchSequence([jsonResponse({ ok: true })]);
    const proxyToBackend = await loadProxy();

    await proxyToBackend(
      makeRequest("http://localhost:3458/django/user/logout/", {
        method: "POST",
        headers: {
          origin: "http://localhost:3458",
          referer: "http://localhost:3458/account/",
        },
      })
    );

    const forwarded = calls[0][1]?.headers as Headers;
    expect(forwarded.get("origin")).toBe("http://127.0.0.1:8000");
    expect(forwarded.get("referer")).toBe("http://127.0.0.1:8000/");
  });

  it("rewrites Origin for a 127.0.0.1 frontend even though NextURL normalises it to localhost", async () => {
    const { calls } = mockFetchSequence([jsonResponse({ ok: true })]);
    const proxyToBackend = await loadProxy();

    await proxyToBackend(
      makeRequest("http://127.0.0.1:3110/django/user/logout/", {
        method: "POST",
        // Next's NextURL turns 127.0.0.1 into localhost; the browser's
        // Origin and the Host header keep the address the user typed.
        nextUrl: "http://localhost:3110/django/user/logout/",
        headers: {
          host: "127.0.0.1:3110",
          origin: "http://127.0.0.1:3110",
          referer: "http://127.0.0.1:3110/account/",
        },
      })
    );

    const forwarded = calls[0][1]?.headers as Headers;
    expect(forwarded.get("origin")).toBe("http://127.0.0.1:8000");
    expect(forwarded.get("referer")).toBe("http://127.0.0.1:8000/");
  });

  it("passes a foreign Origin and Referer through unmodified", async () => {
    const { calls } = mockFetchSequence([jsonResponse({ ok: true })]);
    const proxyToBackend = await loadProxy();

    await proxyToBackend(
      makeRequest("http://localhost:3458/django/user/logout/", {
        method: "POST",
        headers: {
          origin: "http://evil.example",
          referer: "http://evil.example/attack",
        },
      })
    );

    const forwarded = calls[0][1]?.headers as Headers;
    expect(forwarded.get("origin")).toBe("http://evil.example");
    expect(forwarded.get("referer")).toBe("http://evil.example/attack");
  });

  it("strips headers named in the Connection header", async () => {
    const { calls } = mockFetchSequence([jsonResponse({ ok: true })]);
    const proxyToBackend = await loadProxy();

    await proxyToBackend(
      makeRequest("http://localhost:3458/django/user/get_csrf_token/", {
        headers: {
          connection: "X-Custom-Hop",
          "X-Custom-Hop": "secret",
          "X-Keep": "yes",
        },
      })
    );

    const forwarded = calls[0][1]?.headers as Headers;
    expect(forwarded.get("x-custom-hop")).toBeNull();
    expect(forwarded.get("connection")).toBeNull();
    expect(forwarded.get("x-keep")).toBe("yes");
  });

  it("returns a bodyless response for HEAD", async () => {
    mockFetchSequence([new Response("upstream body", { status: 200 })]);
    const proxyToBackend = await loadProxy();

    const response = await proxyToBackend(
      makeRequest("http://localhost:3458/django/user/get_csrf_token/", { method: "HEAD" })
    );

    expect(response.status).toBe(200);
    expect(response.body).toBeNull();
  });

  it.each([
    ["/django/api/v1/listings/?page=2&search=a%20b", "http://127.0.0.1:8000/api/v1/listings/?page=2&search=a%20b"],
    ["/django/user/get_csrf_token/", "http://127.0.0.1:8000/user/get_csrf_token/"],
    ["/django/payment/intents/", "http://127.0.0.1:8000/payment/intents/"],
    ["/django/health/", "http://127.0.0.1:8000/health/"],
    ["/django/media/photo.jpg", "http://127.0.0.1:8000/media/photo.jpg"],
  ])("forwards the allowlisted path %s unchanged", async (path, expected) => {
    const { calls } = mockFetchSequence([jsonResponse({ ok: true })]);
    const proxyToBackend = await loadProxy();

    const response = await proxyToBackend(makeRequest(`http://localhost:3458${path}`));

    expect(response.status).toBe(200);
    expect(calls).toHaveLength(1);
    expect(String(calls[0][0])).toBe(expected);
  });

  it.each([
    "/django/admin/",
    "/django/admin/login/",
    "/django/api/schema/",
    "/django/api/docs/",
    "/django/static/admin/css/base.css",
    "/django/nonexistent-xyz/",
  ])("returns 404 without contacting Django for %s", async (path) => {
    const { calls } = mockFetchSequence([]);
    const proxyToBackend = await loadProxy();

    const response = await proxyToBackend(makeRequest(`http://localhost:3458${path}`));

    expect(response.status).toBe(404);
    expect(calls).toHaveLength(0);
  });

  it.each([
    "/django/%2e%2e/admin/",
    "/django/%2E%2E/admin/",
    "/django/..%2fadmin/",
    "/django/%2e%2e%2fadmin/",
    "/django/..%5cadmin/",
    "/django/%2e%2e%5cadmin/",
    "/django/..\\admin/",
    "/django/user\\..\\admin/",
    "/django/user/..%2f..%2fadmin/",
  ])("rejects encoded traversal without fetching an admin path for %s", async (path) => {
    const { calls } = mockFetchSequence([]);
    const proxyToBackend = await loadProxy();

    const response = await proxyToBackend(makeRequest(`http://localhost:3458${path}`));

    expect(response.status).toBe(404);
    expect(calls).toHaveLength(0);
    expect(calls.some(([input]) => String(input).includes("/admin/"))).toBe(false);
  });

  it("does not follow a backend redirect to a non-allowlisted path", async () => {
    const { calls } = mockFetchSequence([
      new Response(null, { status: 302, headers: { location: "/admin/login/?next=/admin/" } }),
    ]);
    const proxyToBackend = await loadProxy();

    const response = await proxyToBackend(makeRequest("http://localhost:3458/django/user/login/"));

    expect(response.status).toBe(302);
    expect(calls).toHaveLength(1);
    expect(String(calls[0][0])).toBe("http://127.0.0.1:8000/user/login/");
    expect(calls.some(([input]) => String(input).includes("/admin/"))).toBe(false);
  });

  it("does not follow a redirect whose target escapes the allowlist after decoding", async () => {
    const { calls } = mockFetchSequence([
      new Response(null, { status: 302, headers: { location: "/user/..%2fadmin/" } }),
    ]);
    const proxyToBackend = await loadProxy();

    const response = await proxyToBackend(makeRequest("http://localhost:3458/django/user/login/"));

    expect(response.status).toBe(302);
    expect(calls).toHaveLength(1);
    expect(calls.some(([input]) => String(input).includes("/admin/"))).toBe(false);
  });
});
