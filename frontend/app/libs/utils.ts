import { type ClassValue, clsx } from "clsx"
import { twMerge } from "tailwind-merge"

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs))
}

/** Characters that can smuggle a redirect off-origin: control characters and backslashes. */
const UNSAFE_REDIRECT_CHARACTERS = /[\\\u0000-\u001f\u007f]/;

/**
 * Only allow same-origin relative redirects (prevents open redirects).
 *
 * Browsers treat `\` like `/` in http(s) URLs, so `/\evil.example` normalises
 * to protocol-relative `//evil.example`. Percent-encoding can hide the same
 * characters, so the value is decoded a few times before the final check.
 */
export function safeRedirectPath(value: string | null | undefined, fallback = "/properties"): string {
  if (!value || !value.startsWith("/") || value.startsWith("//")) return fallback;

  let candidate = value;
  for (let depth = 0; depth < 5; depth += 1) {
    if (UNSAFE_REDIRECT_CHARACTERS.test(candidate)) return fallback;
    let decoded: string;
    try {
      decoded = decodeURIComponent(candidate);
    } catch {
      // Malformed encoding cannot hide a host; keep the last candidate.
      break;
    }
    if (decoded === candidate) break;
    candidate = decoded;
  }
  if (UNSAFE_REDIRECT_CHARACTERS.test(candidate)) return fallback;
  if (!candidate.startsWith("/") || candidate.startsWith("//")) return fallback;

  // Last line of defence: the URL parser applies the browser's own
  // normalisation (backslashes, schemes) and the result must stay same-origin.
  const base = typeof window === "undefined" ? "http://localhost" : window.location.origin;
  try {
    if (new URL(value, base).origin !== base) return fallback;
  } catch {
    return fallback;
  }

  return value;
}

