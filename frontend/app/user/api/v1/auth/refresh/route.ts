import type { NextRequest } from "next/server";
import { proxyToBackend } from "@/app/libs/backendProxy";

/**
 * The refresh cookie is scoped to `Path=/user/api/v1/auth/refresh/` by the
 * backend, so the browser must call this exact path for the cookie to be sent.
 * Everything else goes through `/django/...`.
 */
export function POST(request: NextRequest) {
  return proxyToBackend(request);
}
