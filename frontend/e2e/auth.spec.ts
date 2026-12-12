import { expect, test } from "@playwright/test";

import { SEEKER, computedStyle, login } from "./fixtures";

test("seeded seeker can sign in and is shown as authenticated", async ({ page }) => {
  await page.goto("/login");

  // Focus ring: keyboard focus must produce a visible ring, not just an
  // outline-none reset (FD-01).
  const email = page.getByLabel("Email");
  await email.focus();
  await expect.poll(() => computedStyle(email, "box-shadow")).not.toBe("none");

  await email.fill(SEEKER.email);
  await page.getByLabel("Password").fill(SEEKER.password);
  await page.getByRole("button", { name: "Sign in" }).click();

  await expect(page).toHaveURL(/\/properties$/);

  // The header renders the signed-in identity from the /me probe.
  await page.goto("/");
  await expect(page.getByText(`Welcome, ${SEEKER.username}`)).toBeVisible();

  // Authenticated-only page: the signed-out prompt must be gone.
  await page.goto("/saved");
  await expect(page.getByRole("heading", { level: 1, name: "Saved properties" })).toBeVisible();
  await expect(page.getByText("Sign in to keep a shortlist while you search.")).toHaveCount(0);
});
