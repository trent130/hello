import { expect, test } from "@playwright/test";

import { computedStyle } from "./fixtures";

test("home page shows the hero and links to the property search", async ({ page }) => {
  await page.goto("/");

  await expect(
    page.getByRole("heading", { level: 1, name: /your gateway to trusted property/i })
  ).toBeVisible();

  const cta = page.getByRole("link", { name: "Start exploring" });
  await expect(cta).toBeVisible();

  // Hover state: the primary CTA changes its background (desktop pointer only).
  const restingBackground = await computedStyle(cta, "background-color");
  await cta.hover();
  await expect
    .poll(() => computedStyle(cta, "background-color"))
    .not.toBe(restingBackground);

  // Pressed state: :active scales the CTA down. Move off before releasing so
  // the press does not turn into a navigation.
  const box = await cta.boundingBox();
  expect(box).not.toBeNull();
  if (box) {
    await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2);
    await page.mouse.down();
    await expect.poll(() => computedStyle(cta, "transform")).not.toBe("none");
    await page.mouse.move(0, 0);
    await page.mouse.up();
  }

  await cta.click();
  await expect(page).toHaveURL(/\/properties$/);
  await expect(
    page.getByRole("heading", { level: 1, name: /find a place that fits your life/i })
  ).toBeVisible();
});
