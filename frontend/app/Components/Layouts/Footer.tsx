import { Mail, Phone } from "lucide-react";
import Image from "next/image";
import Link from "next/link";
import { Button } from "../ui/Button";
import Footerimg from "../../Public/Image/footerimg.png";
import "./footer.css";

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
    <footer className="relative flex flex-col border-t border-border bg-surface">
      <div className="topper mx-4 mt-8 flex flex-col items-center rounded-card md:flex-row">
        <Image
          src={Footerimg}
          alt="Tinted house with a blue roof"
          width={400}
          height={400}
          className="mb-4 md:mb-0 md:mr-8"
        />
        <div className="text-center text-brand-foreground md:text-left">
          <h2 className="mb-2 text-2xl font-bold">Stay in the loop</h2>
          <p className="mb-4">
            Get product updates and new listings. Email us to subscribe to the newsletter.
          </p>
          <Button variant="primary" size="lg" asChild>
            <a href="mailto:support@nyumba.co.ke?subject=Newsletter%20subscription">Email us</a>
          </Button>
          <p className="mt-2 text-sm">You can unsubscribe at any time.</p>
        </div>
      </div>

      <div className="mx-auto w-full max-w-content px-4 py-8">
        <div className="grid grid-cols-1 gap-8 md:grid-cols-6">
          <div className="md:col-span-2">
            <p className="mb-4 max-w-sm text-muted-foreground">
              Nyumba helps people across Kenya find trusted homes and spaces, and helps
              providers manage them.
            </p>
          </div>

          {linkGroups.map((group) => (
            <div key={group.title}>
              <h3 className="mb-4 font-semibold text-foreground">{group.title}</h3>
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

          <div>
            <h3 className="mb-4 font-semibold text-foreground">Contact us</h3>
            <ul className="space-y-2 text-sm">
              <li className="flex items-center gap-2">
                <Phone aria-hidden="true" size={16} className="text-subtle" />
                <a href="tel:+254700000000" className="text-muted-foreground hover:text-foreground">
                  +254 700 000 000
                </a>
              </li>
              <li className="flex items-center gap-2">
                <Mail aria-hidden="true" size={16} className="text-subtle" />
                <a
                  href="mailto:support@nyumba.co.ke"
                  className="text-muted-foreground hover:text-foreground"
                >
                  support@nyumba.co.ke
                </a>
              </li>
            </ul>
          </div>
        </div>

        <div className="mt-8 flex flex-col items-center justify-between gap-4 border-t border-border pt-8 sm:flex-row">
          <p className="text-sm text-muted-foreground">
            © {new Date().getFullYear()} Nyumba. All rights reserved.
          </p>
          <div className="flex gap-4 text-sm text-muted-foreground">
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
