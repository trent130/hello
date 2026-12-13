"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { Menu, User, X } from "lucide-react";
import { Avatar, AvatarFallback } from "../ui/Avatar";
import { Button } from "../ui/Button";
import { Skeleton } from "../ui/Spinner";
import { useAuth } from "../../Pages/API/AuthProvider";

const navigation = [
  { href: "/properties?listing_type=sale", label: "Buy" },
  { href: "/properties?listing_type=rent", label: "Rent" },
  { href: "/provider/listings", label: "Sell" },
  { href: "/properties", label: "Explore" },
  { href: "/about", label: "About" },
  { href: "/account", label: "Profile" },
  { href: "/Pages/contact/", label: "Contact" },
];

export default function Header() {
  const { user, logout, loading } = useAuth();
  const pathname = usePathname();
  const [menuOpen, setMenuOpen] = useState(false);
  const toggleRef = useRef<HTMLButtonElement | null>(null);
  const displayName = user?.username ?? "";

  useEffect(() => {
    setMenuOpen(false);
  }, [pathname]);

  useEffect(() => {
    if (!menuOpen) return;
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setMenuOpen(false);
        // The panel unmounts on close; keep focus on the toggle instead of <body>.
        toggleRef.current?.focus();
      }
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [menuOpen]);

  return (
    <nav
      aria-label="Primary"
      className="sticky top-0 z-50 flex items-center justify-between border-b border-border bg-surface px-4 py-3"
    >
      <Link
        href="/"
        aria-label="Nyumba home"
        className="flex items-center gap-2.5 rounded-control"
      >
        <SurveyMark />
        <span className="font-display text-lg font-bold tracking-tight text-foreground">
          Nyumba
        </span>
      </Link>

      {/* Desktop navigation */}
      <ul className="hidden items-center gap-8 md:flex">
        {navigation.map((item) => (
          <li key={item.label}>
            <Link
              href={item.href}
              className="inline-flex min-h-11 items-center border-b-2 border-transparent text-sm font-medium text-muted-foreground transition-colors hover:border-brand hover:text-foreground"
            >
              {item.label}
            </Link>
          </li>
        ))}
      </ul>

      <div className="flex min-w-0 items-center gap-2 sm:gap-3">
        {loading ? (
          <Skeleton className="h-9 w-40" />
        ) : displayName ? (
          <>
            <span className="hidden text-sm font-medium text-muted-foreground sm:inline">
              Welcome, {displayName}
            </span>
            <Avatar aria-hidden="true">
              <AvatarFallback className="bg-brand-soft text-brand">
                <User className="h-5 w-5" />
              </AvatarFallback>
            </Avatar>
            <Button variant="ghost" size="sm" onClick={() => void logout()}>
              Log out
            </Button>
          </>
        ) : (
          <>
            <Button variant="ghost" size="sm" asChild className="hidden sm:inline-flex">
              <Link href="/register">Create account</Link>
            </Button>
            <Button size="sm" asChild>
              <Link href="/login">Sign in</Link>
            </Button>
          </>
        )}

        {/* Mobile menu toggle */}
        <Button
          ref={toggleRef}
          type="button"
          variant="ghost"
          size="icon"
          className="md:hidden"
          aria-expanded={menuOpen}
          aria-controls={menuOpen ? "mobile-navigation" : undefined}
          aria-label={menuOpen ? "Close menu" : "Open menu"}
          onClick={() => setMenuOpen((open) => !open)}
        >
          {menuOpen ? (
            <X aria-hidden="true" className="h-6 w-6" />
          ) : (
            <Menu aria-hidden="true" className="h-6 w-6" />
          )}
        </Button>
      </div>

      {menuOpen && (
        <div
          id="mobile-navigation"
          className="absolute inset-x-0 top-full border-t border-border bg-surface p-4 shadow-pop md:hidden"
        >
          <ul className="flex flex-col">
            {navigation.map((item) => (
              <li key={item.label}>
                <Link
                  href={item.href}
                  onClick={() => setMenuOpen(false)}
                  className="flex min-h-11 items-center rounded-control px-3 text-sm font-medium text-foreground hover:bg-surface-muted"
                >
                  {item.label}
                </Link>
              </li>
            ))}
          </ul>
        </div>
      )}
    </nav>
  );
}

/**
 * The Nyumba mark: a plot boundary with a gable inside it. Drawn, not
 * imported, so it inherits the current theme.
 */
function SurveyMark() {
  return (
    <svg
      aria-hidden="true"
      viewBox="0 0 32 32"
      className="h-7 w-7 shrink-0 text-brand"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.75"
      strokeLinejoin="round"
    >
      <path d="M4 7 L16 2 L28 7 L28 25 L16 30 L4 25 Z" />
      <path d="M11 20 L11 14 L16 11 L21 14 L21 20 Z" />
    </svg>
  );
}
