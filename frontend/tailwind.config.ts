import type { Config } from "tailwindcss";

const config: Config = {
  content: [
    "./pages/**/*.{js,ts,jsx,tsx,mdx}",
    "./components/**/*.{js,ts,jsx,tsx,mdx}",
    "./app/**/*.{js,ts,jsx,tsx,mdx}",
  ],
  future: {
    // Only apply hover styles on devices that can actually hover (FD-04).
    hoverOnlyWhenSupported: true,
  },
  theme: {
    extend: {
      colors: {
        background: "var(--background)",
        foreground: "var(--foreground)",
        surface: {
          DEFAULT: "var(--surface)",
          muted: "var(--surface-muted)",
        },
        brand: {
          DEFAULT: "var(--brand)",
          strong: "var(--brand-strong)",
          soft: "var(--brand-soft)",
          foreground: "var(--brand-foreground)",
        },
        muted: {
          DEFAULT: "var(--surface-muted)",
          foreground: "var(--muted-foreground)",
        },
        subtle: "var(--subtle-foreground)",
        destructive: {
          DEFAULT: "var(--destructive)",
          foreground: "var(--destructive-foreground)",
          soft: "var(--destructive-soft)",
        },
        success: {
          DEFAULT: "var(--success)",
          soft: "var(--success-soft)",
        },
        warning: {
          DEFAULT: "var(--warning)",
          soft: "var(--warning-soft)",
        },
        border: "var(--border)",
        input: "var(--border-strong)",
        ring: "var(--ring)",
      },
      borderRadius: {
        // A survey sheet is trimmed, not pill-shaped. Radii stay small and
        // deliberate so the drawn rules read as drafting, not as cards.
        control: "0.25rem",
        card: "0.375rem",
        sheet: "0.5rem",
      },
      boxShadow: {
        // Paper lifts off the desk by a hair, nothing more.
        card: "0 1px 1px 0 rgb(20 25 23 / 0.04)",
        pop: "0 12px 28px -14px rgb(20 25 23 / 0.3)",
      },
      maxWidth: {
        content: "78rem",
        measure: "68ch",
      },
      fontFamily: {
        // Zilla Slab sets the voice: stone lintels, surveyed headings.
        display: ["var(--font-zilla)", "Georgia", "serif"],
        // IBM Plex Sans carries the body: humanist, technical, form-legible.
        sans: ["var(--font-plex-sans)", "system-ui", "sans-serif"],
        // IBM Plex Mono stamps numbers that have to line up.
        mono: ["var(--font-plex-mono)", "ui-monospace", "monospace"],
      },
      fontSize: {
        // A compact type scale; line lengths stay under 80 characters.
        "2xs": ["0.6875rem", { lineHeight: "1rem" }],
      },
      letterSpacing: {
        stamp: "0.14em",
      },
    },
  },
  plugins: [],
};
export default config;
