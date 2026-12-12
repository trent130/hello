import { expect, test } from "@playwright/test";

import { PROPERTY_TITLES } from "./fixtures";

test("property detail opens from the list and shows the title", async ({ page }) => {
  await page.goto("/properties");

  const card = page
    .getByRole("link")
    .filter({ hasText: PROPERTY_TITLES.apartment })
    .first();
  await expect(card).toBeVisible();
  await card.click();

  await expect(page).toHaveURL(/\/properties\/[^/]+$/);
  await expect(
    page.getByRole("heading", { level: 1, name: PROPERTY_TITLES.apartment })
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Back to properties", exact: true })
  ).toBeVisible();
  await expect(page.getByText(/12 Argwings Kodhek Road, Nairobi/)).toBeVisible();
});
