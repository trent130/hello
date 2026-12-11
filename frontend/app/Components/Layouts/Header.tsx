"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { Menu, TrendingUp, User, X } from "lucide-react";
import { Button } from "../ui/Button";
import { Avatar, AvatarFallback } from "../ui/avatar";
import { useAuth } from "../../Pages/API/authCheck";

const navigation = [
  { href: "/properties?listing_type=sale", label: "Buy" },
  { href: "/properties?listing_type=rent", label: "Rent" },
  { href: "/provider/listings", label: "Sell" },
  { href: "/about", label: "About" },
  { href: "/account", label: "Profile" },
  { href: "/properties", label: "Explore" },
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
      className="fixed top-0 left-0 right-0 z-50 flex items-center justify-between bg-white px-4 py-3 shadow-sm"
    >
      <Link href="/" aria-label="Nyumba home" className="flex items-center">
        <TrendingUp aria-hidden="true" color="black" className="h-6 w-6" />
      </Link>

      {/* Desktop navigation */}
      <ul className="hidden space-x-10 md:flex">
        {navigation.map((item) => (
          <li key={item.label}>
            <Link
              href={item.href}
              className="inline-flex min-h-11 items-center text-gray-600 hover:text-gray-900"
            >
              {item.label}
            </Link>
          </li>
        ))}
      </ul>

      <div className="flex items-center space-x-3">
        {loading ? (
          <span
            aria-hidden="true"
            className="block h-9 w-40 animate-pulse rounded-md bg-slate-100 motion-reduce:animate-none"
          />
        ) : displayName ? (
          <>
            <span className="hidden text-sm font-medium text-gray-700 sm:inline">
              Welcome, {displayName}
            </span>
            <Avatar aria-hidden="true">
              <AvatarFallback>
                <User className="h-5 w-5" />
              </AvatarFallback>
            </Avatar>
            <Button
              variant="ghost"
              size="sm"
              className="min-h-11"
              onClick={() => void logout()}
            >
              Log Out
            </Button>
          </>
        ) : (
          <>
            <Button variant="ghost" size="sm" className="min-h-11" asChild>
              <Link href="/register">New Here?</Link>
            </Button>
            <Button size="sm" className="min-h-11" asChild>
              <Link href="/login">Log In</Link>
            </Button>
          </>
        )}

        {/* Mobile menu toggle */}
        <button
          ref={toggleRef}
          type="button"
          aria-expanded={menuOpen}
          aria-controls={menuOpen ? "mobile-navigation" : undefined}
          aria-label={menuOpen ? "Close menu" : "Open menu"}
          onClick={() => setMenuOpen((open) => !open)}
          className="inline-flex h-11 w-11 items-center justify-center rounded-md text-gray-700 hover:bg-gray-50 md:hidden"
        >
          {menuOpen ? <X aria-hidden="true" className="h-6 w-6" /> : <Menu aria-hidden="true" className="h-6 w-6" />}
        </button>
      </div>

      {menuOpen && (
        <div
          id="mobile-navigation"
          className="absolute left-0 right-0 top-full border-t border-gray-100 bg-white p-4 shadow-md md:hidden"
        >
          <ul className="flex flex-col">
            {navigation.map((item) => (
              <li key={item.label}>
                <Link
                  href={item.href}
                  onClick={() => setMenuOpen(false)}
                  className="flex min-h-11 items-center rounded-md px-3 text-gray-700 hover:bg-gray-50"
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
