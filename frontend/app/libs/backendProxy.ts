import type { NextRequest } from "next/server";

const configuredApiUrl = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://127.0.0.1:8000";
const API_ORIGIN = configuredApiUrl.replace(/\/+$/, "");
const API_URL_ORIGIN = new URL(API_ORIGIN).origin;

const HOP_BY_HOP_HEADERS = [
  "connection",
  "keep-alive",
  "proxy-authenticate",
  "proxy-authorization",
  "te",
  "trailer",
  "transfer-encoding",
  "upgrade",
];

// Never forward client-supplied forwarding headers: Django would trust them
// for throttle identity, TLS detection and host checks when configured to.
const UNTRUSTED_FORWARDING_HEADERS = [
  "forwarded",
  "x-forwarded-for",
  "x-forwarded-host",
  "x-forwarded-proto",
  "x-real-ip",
];

const REDIRECT_STATUSES = new Set([301, 302, 303, 307, 308]);
const MAX_REDIRECTS = 2;

// Only the API surface the UI uses is reachable through this proxy. Admin,
// schema, docs, static files and anything else stay on the backend network.
const ALLOWED_BACKEND_PREFIXES = ["/api/v1/", "/user/", "/payment/", "/health/", "/media/"];

function notFound(): Response {
  return new Response(null, { status: 404 });
}

/**
 * Allowlist check on a URL pathname (already dot-normalised by URL parsing).
 * Percent escapes are decoded too because Django's PATH_INFO is decoded:
 * `/user/..%2fadmin/` must not pass as `/user/...`. Dot segments that only
 * appear after decoding are rejected rather than resolved.
 */
function isAllowedBackendPath(pathname: string): boolean {
  let decoded: string;
  try {
    decoded = decodeURIComponent(pathname);
  } catch {
    return false;
  }
  const hasDotSegment = decoded
    .replace(/\\/g, "/")
    .split("/")
    .some((segment) => segment === "." || segment === "..");
  if (hasDotSegment) return false;
  return ALLOWED_BACKEND_PREFIXES.some((prefix) => pathname.startsWith(prefix));
}

function isBackendOrigin(url: URL): boolean {
  return url.origin === API_URL_ORIGIN;
}

/**
 * Whether `value` (an Origin or Referer URL) addresses `host` (the raw Host
 * header). Hosts are compared, not origins: NextURL normalises 127.0.0.1 and
 * ::1 to "localhost", so `request.nextUrl.origin` does not match what the
 * browser sent.
 */
function isSameOrigin(value: string | null, host: string | null): boolean {
  if (!value || !host) return false;
  try {
    return new URL(value).host.toLowerCase() === new URL(`http://${host}`).host.toLowerCase();
  } catch {
    return false;
  }
}

function toClientResponse(response: Response, requestMethod: string): Response {
  const responseHeaders = new Headers();
  response.headers.forEach((value, key) => {
    if (!["set-cookie", "content-encoding", "content-length", "transfer-encoding"].includes(key)) {
      responseHeaders.append(key, value);
    }
  });
  // Multiple Set-Cookie headers must stay separate.
  (response.headers.getSetCookie?.() ?? []).forEach((cookie) => responseHeaders.append("set-cookie", cookie));

  return new Response(requestMethod === "HEAD" ? null : response.body, {
    status: response.status,
    statusText: response.statusText,
    headers: responseHeaders,
  });
}

/**
 * Same-origin proxy to Django. Forwards allowlisted API paths exactly as
 * received (including trailing slashes), follows only backend-origin redirects
 * that stay inside the API surface, and never leaks an upstream error as a 500.
 */
export async function proxyToBackend(request: NextRequest): Promise<Response> {
  const pathname = request.nextUrl.pathname;
  const backendPath = pathname.startsWith("/django") ? pathname.slice("/django".length) : pathname;

  let target: URL;
  try {
    target = new URL(`${API_ORIGIN}${backendPath}${request.nextUrl.search}`);
  } catch {
    return notFound();
  }
  // Check the final normalised path, never the raw request string.
  if (!isAllowedBackendPath(target.pathname)) {
    return notFound();
  }

  const headers = new Headers(request.headers);
  headers.delete("host");
  headers.delete("content-length");
  // RFC 9110: headers named in `Connection` are hop-by-hop as well.
  const connectionTokens = (headers.get("connection") ?? "")
    .split(",")
    .map((token) => token.trim().toLowerCase())
    .filter(Boolean);
  [...HOP_BY_HOP_HEADERS, ...UNTRUSTED_FORWARDING_HEADERS, ...connectionTokens].forEach((header) =>
    headers.delete(header)
  );
  // Django's CSRF origin check compares Origin with the Host it sees. Rewrite
  // only the browser's own origin for this frontend; a foreign Origin must
  // reach Django unchanged so that it is rejected. The Host header is read
  // before it is dropped and is not normalised, unlike NextURL.
  const frontendHost = request.headers.get("host");
  if (isSameOrigin(headers.get("origin"), frontendHost)) headers.set("origin", API_ORIGIN);
  if (isSameOrigin(headers.get("referer"), frontendHost)) headers.set("referer", `${API_ORIGIN}/`);

  let method = request.method;
  let body: ArrayBuffer | undefined = ["GET", "HEAD"].includes(method)
    ? undefined
    : await request.arrayBuffer();

  for (let hop = 0; hop <= MAX_REDIRECTS; hop += 1) {
    let response: Response;
    try {
      response = await fetch(target, { method, headers, body, redirect: "manual" });
    } catch {
      return new Response(JSON.stringify({ detail: "The backend is not reachable." }), {
        status: 502,
        headers: { "content-type": "application/json" },
      });
    }

    const location = response.headers.get("location");
    if (!REDIRECT_STATUSES.has(response.status) || !location || hop === MAX_REDIRECTS) {
      return toClientResponse(response, request.method);
    }

    const nextTarget = new URL(location, target);
    if (!isBackendOrigin(nextTarget) || !isAllowedBackendPath(nextTarget.pathname)) {
      // Do not follow off-origin redirects or redirects out of the API surface;
      // hand the 3xx back to the browser.
      return toClientResponse(response, request.method);
    }

    // Match fetch's redirect semantics: 303 (and POST on 301/302) becomes GET.
    if (response.status === 303 || ([301, 302].includes(response.status) && !["GET", "HEAD"].includes(method))) {
      method = "GET";
      body = undefined;
      headers.delete("content-type");
    }
    target = nextTarget;
  }

  return new Response(JSON.stringify({ detail: "Too many backend redirects." }), {
    status: 502,
    headers: { "content-type": "application/json" },
  });
}
