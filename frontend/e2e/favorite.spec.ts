import { expect, test } from "@playwright/test";

import { PROPERTY_TITLES, login } from "./fixtures";

test("favoriting a property lists it on the saved page", async ({ page }) => {
  await login(page);

  const card = page
    .getByRole("link")
    .filter({ hasText: PROPERTY_TITLES.townhouse })
    .first();
  await card.click();
  await expect(page).toHaveURL(/\/properties\/[^/]+$/);

  // The seed resets the seeker's favorites, so the toggle starts unsaved.
  const saveButton = page.getByRole("button", { name: "Save property" });
  await expect(saveButton).toBeVisible();
  await saveButton.click();
  await expect(page.getByRole("button", { name: "Saved" })).toBeVisible();

  await page.goto("/saved");
  await expect(page.getByRole("heading", { level: 1, name: "Saved properties" })).toBeVisible();
  await expect(
    page.getByRole("link").filter({ hasText: PROPERTY_TITLES.townhouse }).first()
  ).toBeVisible();
  await expect(page.getByText("Nothing saved yet")).toHaveCount(0);
});
