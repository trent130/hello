"use client";

import { usePathname } from "next/navigation";
import Header from "./Header";
import Footer from "./Footer";

const bareRoutes = ["/login", "/register"];

export function SiteChrome({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const isBare = bareRoutes.some((route) => pathname === route);

  return (
    <>
      {!isBare && (
        <a
          href="#main"
          className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-4 focus:z-[60] focus:rounded-control focus:border focus:border-border focus:bg-surface focus:px-4 focus:py-2 focus:text-foreground focus:shadow-card"
        >
          Skip to content
        </a>
      )}
      {!isBare && <Header />}
      <div id="main">{children}</div>
      {!isBare && <Footer />}
    </>
  );
}
