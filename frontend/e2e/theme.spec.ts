import { expect, test } from "@playwright/test";

// Regression: with an OS dark-mode preference, daisyUI used to flip the page
// to a dark color-scheme, making native inputs dark while their text stayed
// dark (unreadable). The app is designed light, so controls must stay light.
test.describe("theme", () => {
  test.use({ colorScheme: "dark" });

  test("inputs stay readable when the OS prefers dark mode", async ({ page }) => {
    await page.goto("/login");
    const input = page.getByLabel(/email/i).first();
    await expect(input).toBeVisible();
    await input.fill("someone@example.com");

    const styles = await input.evaluate((element) => {
      const computed = getComputedStyle(element);
      return {
        colorScheme: computed.colorScheme,
        background: computed.backgroundColor,
        color: computed.color,
      };
    });

    expect(styles.colorScheme).toBe("light");
    expect(styles.background).toBe("rgb(255, 255, 255)");
    expect(styles.color).toBe("rgb(23, 23, 23)");
  });
});
