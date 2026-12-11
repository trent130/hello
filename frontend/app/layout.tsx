import type { Metadata, Viewport } from "next";
import localFont from "next/font/local";
import { Providers } from "./Components/providers";
import { SiteChrome } from "./Components/Layouts/SiteChrome";
import "./style/globals.css";

const geistSans = localFont({
  src: "./fonts/GeistVF.woff",
  variable: "--font-geist-sans",
  weight: "100 900",
});
const geistMono = localFont({
  src: "./fonts/GeistMonoVF.woff",
  variable: "--font-geist-mono",
  weight: "100 900",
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
  themeColor: "#059669",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body
        className={`${geistSans.variable} ${geistMono.variable} font-sans antialiased`}
      >
        <Providers>
          <SiteChrome>{children}</SiteChrome>
        </Providers>
      </body>
    </html>
  );
}
