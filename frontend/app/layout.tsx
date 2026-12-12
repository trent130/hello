import type { Metadata, Viewport } from "next";
import localFont from "next/font/local";
import { Providers } from "./Components/Providers";
import { SiteChrome } from "./Components/Layouts/SiteChrome";
import "./style/globals.css";

const zilla = localFont({
  src: [
    { path: "./fonts/zilla-400.woff2", weight: "400", style: "normal" },
    { path: "./fonts/zilla-600.woff2", weight: "600", style: "normal" },
    { path: "./fonts/zilla-700.woff2", weight: "700", style: "normal" },
  ],
  variable: "--font-zilla",
  display: "swap",
  fallback: ["Georgia", "serif"],
});

const plexSans = localFont({
  src: "./fonts/plex-sans-var.woff2",
  weight: "100 900",
  style: "normal",
  variable: "--font-plex-sans",
  display: "swap",
  fallback: ["system-ui", "sans-serif"],
});

const plexMono = localFont({
  src: [
    { path: "./fonts/plex-mono-400.woff2", weight: "400", style: "normal" },
    { path: "./fonts/plex-mono-500.woff2", weight: "500", style: "normal" },
  ],
  variable: "--font-plex-mono",
  display: "swap",
  fallback: ["ui-monospace", "monospace"],
});

export const metadata: Metadata = {
  title: "Nyumba — Find a place to belong",
  description: "Discover trusted homes, land, and commercial property across Kenya.",
  robots: { index: true, follow: true },
  openGraph: {
    title: "Nyumba — Find a place to belong",
    description: "Discover trusted homes, land, and commercial property across Kenya.",
    type: "website",
  },
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  themeColor: "#b03a1c",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body
        className={`${zilla.variable} ${plexSans.variable} ${plexMono.variable} font-sans antialiased`}
      >
        <Providers>
          <SiteChrome>{children}</SiteChrome>
        </Providers>
      </body>
    </html>
  );
}
