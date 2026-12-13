import { describe, expect, it } from "vitest";

import { safeRedirectPath } from "./utils";

describe("safeRedirectPath", () => {
  const fallback = "/properties";

  it.each([
    "//evil.example",
    "/\\evil.example",
    "\\\\evil.example",
    "https://evil.example",
    "javascript:alert(1)",
    "/%5Cevil.example",
    "/%2F%2Fevil.example",
    // Encoded twice: the first decode is still harmless-looking.
    "/%255Cevil.example",
    // Encoded control character.
    "/%0A/evil.example",
  ])("rejects %s", (value) => {
    expect(safeRedirectPath(value)).toBe(fallback);
  });

  it("falls back for empty values", () => {
    expect(safeRedirectPath(null)).toBe(fallback);
    expect(safeRedirectPath(undefined)).toBe(fallback);
    expect(safeRedirectPath("")).toBe(fallback);
  });

  it("keeps a same-origin path with a query", () => {
    expect(safeRedirectPath("/saved?x=1")).toBe("/saved?x=1");
  });
});
