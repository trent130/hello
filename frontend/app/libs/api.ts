const configuredApiUrl = process.env.NEXT_PUBLIC_API_BASE_URL;
if (process.env.NODE_ENV === "production" && !configuredApiUrl) {
  throw new Error("NEXT_PUBLIC_API_BASE_URL must be configured for production builds.");
}

// The browser always talks to the Next.js origin, which proxies to Django through
// the `/django/:path*` rewrite in next.config.mjs. That keeps the CSRF cookie and the
// auth cookies same-origin, so `document.cookie` and SameSite both work.
const DIRECT_API_BASE_URL = (configuredApiUrl ?? "http://127.0.0.1:8000").replace(/\/+$/, "");
const API_BASE_URL = typeof window === "undefined" ? DIRECT_API_BASE_URL : "/django";

/** Builds the request URL without normalizing the endpoint path (trailing slashes matter to Django). */
export function resolveApiUrl(endpoint: string): string {
  return `${API_BASE_URL}${endpoint}`;
}

/**
 * The backend scopes the refresh cookie to `Path=/user/api/v1/auth/refresh/`,
 * so the refresh request has to use that exact same-origin path in the browser
 * (not the `/django` proxy prefix) or the cookie is never attached.
 */
export function resolveRefreshUrl(): string {
  const refreshPath = "/user/api/v1/auth/refresh/";
  return typeof window === "undefined" ? `${DIRECT_API_BASE_URL}${refreshPath}` : refreshPath;
}

export type HttpMethod = "GET" | "POST" | "PUT" | "PATCH" | "DELETE" | "OPTIONS";

interface ApiRequestOptions extends Omit<RequestInit, "body"> {
  method?: HttpMethod;
  query?: Record<string, string | number | boolean | undefined | null>;
  body?: Record<string, unknown> | FormData | undefined;
  authenticated?: boolean;
}

interface ApiErrorPayload {
  detail?: string;
  [key: string]: unknown;
}

export class ApiError<T = ApiErrorPayload> extends Error {
  readonly status: number;
  readonly data: T | null;

  constructor(message: string, status: number, data: T | null) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.data = data;
  }
}

function buildQueryString(query: ApiRequestOptions["query"]): string {
  if (!query) {
    return "";
  }

  const params = new URLSearchParams();
  Object.entries(query).forEach(([key, value]) => {
    if (value === undefined || value === null) {
      return;
    }
    params.append(key, String(value));
  });

  const queryString = params.toString();
  return queryString ? `?${queryString}` : "";
}

function resolveBody(body: ApiRequestOptions["body"]): BodyInit | undefined {
  if (!body) {
    return undefined;
  }

  if (body instanceof FormData) {
    return body;
  }

  return JSON.stringify(body);
}

function defaultHeaders(body: ApiRequestOptions["body"]): HeadersInit {
  if (!body || body instanceof FormData) {
    return {};
  }

  return {
    "Content-Type": "application/json",
  };
}

function getCookie(name: string): string | null {
  if (typeof document === "undefined") return null;
  const value = document.cookie.split("; ").find((cookie) => cookie.startsWith(`${name}=`));
  return value ? decodeURIComponent(value.split("=").slice(1).join("=")) : null;
}

let csrfToken: string | null = null;
let csrfRequest: Promise<string | null> | null = null;

async function requestCsrfToken(): Promise<string | null> {
  try {
    const response = await fetch(resolveApiUrl("/user/get_csrf_token/"), { credentials: "include" });
    if (response.ok) {
      const payload = (await response.json()) as { csrfToken?: string };
      if (payload.csrfToken) {
        return payload.csrfToken;
      }
    }
  } catch {
    // Fall back to the cookie below (same-origin deployments can read it).
  }
  return getCookie("csrftoken");
}

async function ensureCsrfToken(): Promise<string | null> {
  if (csrfToken) return csrfToken;
  if (!csrfRequest) {
    csrfRequest = requestCsrfToken()
      .then((token) => {
        csrfToken = token;
        return token;
      })
      .finally(() => {
        csrfRequest = null;
      });
  }
  return csrfRequest;
}

async function readJson<T>(response: Response): Promise<T | null> {
  const text = await response.text();
  if (!text) {
    return null;
  }

  try {
    return JSON.parse(text) as T;
  } catch {
    return null;
  }
}

function extractErrorMessage(payload: ApiErrorPayload | null, fallback: string): string {
  if (payload) {
    if (typeof payload.detail === "string" && payload.detail) {
      return payload.detail;
    }
    for (const [key, value] of Object.entries(payload)) {
      if (Array.isArray(value) && value.length > 0) {
        const first = String(value[0]);
        return key === "non_field_errors" ? first : `${key}: ${first}`;
      }
      if (typeof value === "string" && value) {
        return value;
      }
    }
  }
  return fallback || "Request failed";
}

const AUTH_ENDPOINTS_WITHOUT_REFRESH = [
  "/user/api/v1/auth/login/",
  "/user/api/v1/auth/register/",
  "/user/api/v1/auth/refresh/",
];

let refreshRequest: Promise<boolean> | null = null;

async function refreshAccessToken(): Promise<boolean> {
  if (!refreshRequest) {
    const request = (async () => {
      const token = await ensureCsrfToken();
      const response = await fetch(resolveRefreshUrl(), {
        method: "POST",
        credentials: "include",
        headers: token ? { "X-CSRFToken": token } : undefined,
      });
      if (response.status === 403) {
        csrfToken = null;
      }
      return response.ok;
    })();
    refreshRequest = request.finally(() => {
      refreshRequest = null;
    });
  }
  return refreshRequest;
}

export async function apiFetch<TResponse>(
  endpoint: string,
  options: ApiRequestOptions = {}
): Promise<TResponse> {
  const { query, body, headers, authenticated = true, method = "GET", ...rest } = options;
  const isUnsafeMethod = !["GET", "HEAD", "OPTIONS"].includes(method);

  if (isUnsafeMethod) {
    await ensureCsrfToken();
  }

  const url = `${resolveApiUrl(endpoint)}${buildQueryString(query)}`;
  const baseHeaders: HeadersInit = {
    ...defaultHeaders(body),
    ...(isUnsafeMethod && csrfToken ? { "X-CSRFToken": csrfToken } : {}),
  };

  const performRequest = () =>
    fetch(url, {
      method,
      headers: {
        ...baseHeaders,
        ...(headers ?? {}),
      },
      body: resolveBody(body),
      credentials: authenticated ? "include" : "omit",
      ...rest,
    });

  let response = await performRequest();

  if (response.status === 401 && !AUTH_ENDPOINTS_WITHOUT_REFRESH.includes(endpoint)) {
    const refreshed = await refreshAccessToken();
    if (refreshed) {
      response = await performRequest();
    }
  }

  // Django rotates the CSRF token on login/logout, so the cached one may be stale.
  if (response.ok && ["/user/api/v1/auth/login/", "/user/api/v1/auth/register/", "/user/logout/", "/user/api/v1/auth/refresh/"].includes(endpoint)) {
    csrfToken = null;
  }

  if (!response.ok) {
    const errorPayload = await readJson<ApiErrorPayload>(response);
    if (response.status === 403) {
      // The CSRF token may be stale/rotated; fetch a fresh one next time.
      csrfToken = null;
    }
    const message = extractErrorMessage(errorPayload, response.statusText);
    throw new ApiError(message, response.status, errorPayload);
  }

  if (response.status === 204) {
    return undefined as TResponse;
  }

  const data = await readJson<TResponse>(response);
  if (data === null) {
    throw new ApiError("The server returned an unexpected response.", response.status, null);
  }
  return data;
}

export async function apiFetchJson<TResponse>(
  endpoint: string,
  options: ApiRequestOptions = {}
): Promise<TResponse> {
  return apiFetch<TResponse>(endpoint, options);
}

interface PaginatedCollection<T> {
  count: number;
  next: string | null;
  previous: string | null;
  results: T[];
}

/**
 * Walks every page of a DRF-paginated endpoint (capped at 50 pages) so list
 * pages do not silently drop records beyond the first page.
 */
export async function fetchAllPages<T>(
  endpoint: string,
  options: ApiRequestOptions = {}
): Promise<T[]> {
  const results: T[] = [];
  for (let page = 1; page <= 50; page += 1) {
    const response = await apiFetch<PaginatedCollection<T> | T[]>(endpoint, {
      ...options,
      query: { ...options.query, page },
    });
    if (Array.isArray(response)) {
      results.push(...response);
      return results;
    }
    results.push(...response.results);
    if (!response.next) {
      return results;
    }
  }
  return results;
}

export const apiClient = {
  get: <TResponse>(endpoint: string, options: ApiRequestOptions = {}) =>
    apiFetch<TResponse>(endpoint, { ...options, method: "GET" }),
  post: <TResponse>(endpoint: string, options: ApiRequestOptions = {}) =>
    apiFetch<TResponse>(endpoint, { ...options, method: "POST" }),
  put: <TResponse>(endpoint: string, options: ApiRequestOptions = {}) =>
    apiFetch<TResponse>(endpoint, { ...options, method: "PUT" }),
  patch: <TResponse>(endpoint: string, options: ApiRequestOptions = {}) =>
    apiFetch<TResponse>(endpoint, { ...options, method: "PATCH" }),
  delete: <TResponse>(endpoint: string, options: ApiRequestOptions = {}) =>
    apiFetch<TResponse>(endpoint, { ...options, method: "DELETE" }),
};

export type { ApiRequestOptions };
