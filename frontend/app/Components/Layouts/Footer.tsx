import { Mail, Phone } from "lucide-react";
import Link from "next/link";
import { Button } from "../ui/Button";

const linkGroups = [
  {
    title: "Explore",
    links: [
      { href: "/properties", label: "Properties" },
      { href: "/properties?listing_type=sale", label: "Buy" },
      { href: "/properties?listing_type=rent", label: "Rent" },
      { href: "/provider/listings", label: "List a property" },
    ],
  },
  {
    title: "Your account",
    links: [
      { href: "/saved", label: "Saved properties" },
      { href: "/offers", label: "Offers and requests" },
      { href: "/account", label: "Account" },
      { href: "/Pages/profile", label: "Your profile" },
    ],
  },
  {
    title: "Company",
    links: [
      { href: "/about", label: "About Nyumba" },
      { href: "/Pages/contact/", label: "Contact" },
      { href: "/register", label: "Create an account" },
      { href: "/login", label: "Sign in" },
    ],
  },
];

export default function Footer() {
  return (
    <footer className="border-t border-border bg-surface">
      <div className="mx-auto w-full max-w-content px-4 py-12">
        <div className="grid grid-cols-1 gap-10 sm:grid-cols-2 lg:grid-cols-6">
          <div className="sm:col-span-2 lg:col-span-2">
            <p className="font-display text-lg font-bold text-foreground">Nyumba</p>
            <p className="mt-3 max-w-sm text-sm leading-relaxed text-muted-foreground">
              Nyumba helps people across Kenya find trusted homes and spaces, and helps
              providers manage them.
            </p>
            <div className="mt-5 rounded-sheet border border-border bg-surface-muted p-4">
              <p className="font-mono text-2xs uppercase tracking-stamp text-subtle">
                Newsletter
              </p>
              <p className="mt-1.5 text-sm text-muted-foreground">
                New listings and market notes, by email.
              </p>
              <Button variant="outline" size="sm" asChild className="mt-3">
                <a href="mailto:support@nyumba.co.ke?subject=Newsletter%20subscription">
                  Subscribe by email
                </a>
              </Button>
            </div>
          </div>

          {linkGroups.map((group) => (
            <div key={group.title}>
              <h2 className="mb-4 font-mono text-2xs uppercase tracking-stamp text-subtle">
                {group.title}
              </h2>
              <ul className="space-y-2">
                {group.links.map((link) => (
                  <li key={link.label}>
                    <Link
                      href={link.href}
                      className="text-sm text-muted-foreground underline-offset-4 hover:text-foreground hover:underline"
                    >
                      {link.label}
                    </Link>
                  </li>
                ))}
              </ul>
            </div>
          ))}

          <div className="min-w-0">
            <h2 className="mb-4 font-mono text-2xs uppercase tracking-stamp text-subtle">
              Contact
            </h2>
            <ul className="space-y-2 text-sm">
              <li className="flex min-w-0 items-center gap-2">
                <Phone aria-hidden="true" size={16} className="shrink-0 text-subtle" />
                <a href="tel:+254700000000" className="min-w-0 break-words text-muted-foreground hover:text-foreground">
                  +254 700 000 000
                </a>
              </li>
              <li className="flex min-w-0 items-center gap-2">
                <Mail aria-hidden="true" size={16} className="shrink-0 text-subtle" />
                <a
                  href="mailto:support@nyumba.co.ke"
                  className="min-w-0 break-words text-muted-foreground hover:text-foreground"
                >
                  support@nyumba.co.ke
                </a>
              </li>
            </ul>
          </div>
        </div>

        <div className="mt-10 flex flex-col items-center justify-between gap-4 border-t border-border pt-6 sm:flex-row">
          <p className="font-mono text-2xs uppercase tracking-stamp text-subtle">
            © {new Date().getFullYear()} Nyumba
          </p>
          <div className="flex gap-5 text-sm text-muted-foreground">
            <Link href="/about" className="hover:text-foreground">
              About
            </Link>
            <Link href="/Pages/contact/" className="hover:text-foreground">
              Contact
            </Link>
            <Link href="/properties" className="hover:text-foreground">
              Properties
            </Link>
          </div>
        </div>
      </div>
    </footer>
  );
}
