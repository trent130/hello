import { expect, test } from "@playwright/test";

// FD-02: the header had no mobile navigation. This is the substitute for a
// human visual check on a phone-sized viewport.
test.use({
  viewport: { width: 390, height: 844 },
  isMobile: true,
  hasTouch: true,
});

test("mobile header menu opens and closes", async ({ page }) => {
  await page.goto("/");

  const toggle = page.getByRole("button", { name: "Open menu" });
  await expect(toggle).toBeVisible();
  await expect(toggle).toHaveAttribute("aria-expanded", "false");

  await toggle.click();

  const panel = page.locator("#mobile-navigation");
  const closeButton = page.getByRole("button", { name: "Close menu" });
  await expect(closeButton).toHaveAttribute("aria-expanded", "true");
  await expect(panel).toBeVisible();
  await expect(panel.getByRole("link", { name: "Explore" })).toBeVisible();

  // Escape closes the panel and returns focus to the toggle.
  await page.keyboard.press("Escape");
  await expect(panel).toHaveCount(0);
  await expect(toggle).toBeFocused();

  // Navigating from the panel closes it too.
  await toggle.click();
  await expect(panel).toBeVisible();
  await panel.getByRole("link", { name: "About" }).click();
  await expect(page).toHaveURL(/\/about$/);
  await expect(page.locator("#mobile-navigation")).toHaveCount(0);
});
