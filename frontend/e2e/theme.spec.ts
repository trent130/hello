import { expect, test } from "@playwright/test";

// Regression: with an OS dark-mode preference, daisyUI used to flip the page
// to a dark color-scheme while form text stayed dark (unreadable black on
// black). The theme is now fully token-driven, so the invariant is: the
// control's color-scheme matches the OS preference and typed text keeps a
// readable contrast against the control background in BOTH schemes.
for (const scheme of ["light", "dark"] as const) {
  test(`inputs stay readable with a ${scheme} OS preference`, async ({ page }) => {
    await page.emulateMedia({ colorScheme: scheme });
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

    expect(styles.colorScheme).toBe(scheme);

    const channels = (value: string) => value.match(/\d+/g)!.slice(0, 3).map(Number);
    const luminance = ([r, g, b]: number[]) => {
      const linear = (c: number) => {
        const v = c / 255;
        return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4);
      };
      return 0.2126 * linear(r) + 0.7152 * linear(g) + 0.0722 * linear(b);
    };
    const background = luminance(channels(styles.background));
    const foreground = luminance(channels(styles.color));
    const contrast =
      (Math.max(background, foreground) + 0.05) / (Math.min(background, foreground) + 0.05);

    expect(contrast).toBeGreaterThan(4.5);
  });
}
