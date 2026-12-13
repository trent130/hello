import { expect, test, type Page } from "@playwright/test";

import { SEEKER } from "./fixtures";

/**
 * Regressions for the edge-case review (EF-01..EF-04). These assert layout
 * invariants instead of pixels: no page may scroll horizontally at the
 * supported widths and a hostile `next` may not leave the app origin.
 */

test.beforeEach(async ({ page }) => {
  // Warm the dev server's on-demand compile of /properties: a cold compile can
  // outlast the expect timeout and make the post-login redirect look stuck.
  await page.goto("/properties");
});

async function expectNoHorizontalOverflow(page: Page): Promise<void> {
  await expect
    .poll(
      () => page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth),
      { message: "page must not scroll horizontally" }
    )
    .toBeLessThanOrEqual(1);
}

async function signIn(page: Page): Promise<void> {
  await page.goto("/login");
  await page.getByLabel("Email").fill(SEEKER.email);
  await page.getByLabel("Password").fill(SEEKER.password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/\/properties$/);
}

test("EF-01: a hostile next parameter cannot redirect off-origin after login", async ({ page }) => {
  // `/\evil.example` normalises to protocol-relative in a browser.
  await page.goto("/login?next=%2F%5Cevil.example");
  const appOrigin = new URL(page.url()).origin;

  await page.getByLabel("Email").fill(SEEKER.email);
  await page.getByLabel("Password").fill(SEEKER.password);
  await page.getByRole("button", { name: "Sign in" }).click();

  await expect(page).toHaveURL(/\/properties$/);
  expect(new URL(page.url()).origin).toBe(appOrigin);
});

test("EF-02: signed-out header fits a 320px viewport", async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 800 });
  await page.goto("/");

  const header = page.getByRole("navigation", { name: "Primary" });
  await expect(header.getByRole("link", { name: "Sign in" })).toBeVisible();
  const toggle = header.getByRole("button", { name: "Open menu" });
  await expect(toggle).toBeVisible();

  await expectNoHorizontalOverflow(page);

  // The toggle must be reachable without scrolling.
  const box = await toggle.boundingBox();
  expect(box).not.toBeNull();
  expect(box!.x + box!.width).toBeLessThanOrEqual(320 + 1);

  // The signed-in cluster was also over the viewport before the gaps shrank.
  await signIn(page);
  await expectNoHorizontalOverflow(page);
  const signedInBox = await header.getByRole("button", { name: "Open menu" }).boundingBox();
  expect(signedInBox).not.toBeNull();
  expect(signedInBox!.x + signedInBox!.width).toBeLessThanOrEqual(320 + 1);
});

test("EF-03: footer fits a 768px viewport", async ({ page }) => {
  await page.setViewportSize({ width: 768, height: 900 });
  await page.goto("/");

  await expect(page.getByRole("contentinfo")).toBeVisible();
  await expectNoHorizontalOverflow(page);
});

test("EF-04: offers page wraps unbreakable provider content at 375px", async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 800 });
  await signIn(page);

  const longToken = `https://example.invalid/${"a".repeat(500)}`;
  await page.route("**/api/v1/account/offers/**", (route) =>
    route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        count: 1,
        next: null,
        previous: null,
        results: [
          {
            id: 1,
            property: 1,
            property_slug: longToken,
            offer_type: "offer",
            amount: "150000.00",
            currency: "KES",
            message: longToken,
            expires_at: null,
            status: "submitted",
            provider_response: longToken,
            seeker_name: "E2E Seeker",
            seeker_email: SEEKER.email,
            created_at: "2026-12-14T00:00:00Z",
            updated_at: "2026-12-14T00:00:00Z",
          },
        ],
      }),
    })
  );

  await page.goto("/offers");
  await expect(page.getByText("Provider response")).toBeVisible();
  await expectNoHorizontalOverflow(page);
});

test("EF-07: property detail error state offers a way back and a retry", async ({ page }) => {
  await page.route("**/api/v1/listings/not-a-real-slug/**", (route) =>
    route.fulfill({
      status: 404,
      contentType: "application/json",
      body: JSON.stringify({ detail: "Not found." }),
    })
  );

  await page.goto("/properties/not-a-real-slug");

  await expect(
    page.getByRole("heading", { level: 1, name: "Property not found" })
  ).toBeVisible();
  await expect(page.getByRole("link", { name: "Back to properties" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Try again" })).toBeVisible();
});

test("EF-08: list errors read as one sentence and offer a retry", async ({ page }) => {
  let requests = 0;
  await page.route("**/api/v1/listings/**", (route) => {
    requests += 1;
    return route.fulfill({
      status: 400,
      contentType: "application/json",
      body: JSON.stringify({ min_price: ["Enter a number."] }),
    });
  });

  await page.goto("/properties?min_price=abc");

  await expect(page.getByText("Minimum price: Enter a number.")).toBeVisible();
  const retry = page.getByRole("button", { name: "Try again" });
  await expect(retry).toBeVisible();

  const before = requests;
  await retry.click();
  await expect.poll(() => requests).toBeGreaterThan(before);
});
