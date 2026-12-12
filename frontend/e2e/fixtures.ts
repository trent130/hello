import { expect, type Locator, type Page } from "@playwright/test";

// Must match scripts/seed_e2e.py.
export const SEEKER = {
  email: "seeker@e2e.nyumba.test",
  username: "e2e_seeker",
  password: "E2eSeeker!2345",
} as const;

export const PROVIDER = {
  email: "provider@e2e.nyumba.test",
  username: "e2e_provider",
  password: "E2eProvider!2345",
} as const;

export const PROPERTY_TITLES = {
  apartment: "E2E Kilimani Apartment",
  townhouse: "E2E Karen Townhouse",
} as const;

/** Signs in through the real login form and waits for the default redirect. */
export async function login(
  page: Page,
  credentials: { email: string; password: string } = SEEKER
): Promise<void> {
  await page.goto("/login");
  await page.getByLabel("Email").fill(credentials.email);
  await page.getByLabel("Password").fill(credentials.password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/\/properties$/);
}

/** Reads a computed style so interaction states can be asserted without pixels. */
export function computedStyle(locator: Locator, property: string): Promise<string> {
  return locator.evaluate(
    (element, name) => window.getComputedStyle(element).getPropertyValue(name),
    property
  );
}
