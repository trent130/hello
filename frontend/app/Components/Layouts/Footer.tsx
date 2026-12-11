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
      { href: "/Pages/profile", label: "Tenant profile" },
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
    <footer className="relative flex flex-col">
      <div className="topper mb-8 flex flex-col items-center rounded-lg md:flex-row">
        <Image
          src={Footerimg}
          alt="Tinted house with a blue roof"
          width={400}
          height={400}
          className="mb-4 md:mb-0 md:mr-8"
        />
        <div className="text-center text-white md:text-left">
          <h2 className="mb-2 text-2xl font-bold">Stay in the loop</h2>
          <p className="mb-4">
            Get product updates and new listings. Email us to subscribe to the
            newsletter.
          </p>
          <Button variant="primary" size="lg" asChild>
            <a href="mailto:support@nyumba.co.ke?subject=Newsletter%20subscription">Email us</a>
          </Button>
          <p className="mt-2 text-sm">You can unsubscribe at any time.</p>
        </div>
      </div>

      <div className="lower container mx-auto bg-white px-4 py-8">
        <div className="grid grid-cols-1 gap-8 md:grid-cols-6">
          <div className="md:col-span-2">
            <p className="mb-4 max-w-sm text-black">
              Nyumba helps people across Kenya find trusted homes and spaces,
              and helps providers manage them.
            </p>
          </div>

          {linkGroups.map((group) => (
            <div key={group.title}>
              <h3 className="mb-4 font-bold text-black">{group.title}</h3>
              <ul className="space-y-2">
                {group.links.map((link) => (
                  <li key={link.label}>
                    <Link href={link.href} className="text-gray-600 hover:text-gray-800">
                      {link.label}
                    </Link>
                  </li>
                ))}
              </ul>
            </div>
          ))}

          <div>
            <h3 className="mb-4 font-bold text-black">Contact Us</h3>
            <ul className="space-y-2">
              <li className="flex items-center">
                <Phone aria-hidden="true" size={18} className="mr-2 text-gray-600" />
                <a href="tel:+254700000000" className="text-gray-600 hover:text-gray-800">
                  +254 700 000 000
                </a>
              </li>
              <li className="flex items-center">
                <Mail aria-hidden="true" size={18} className="mr-2 text-gray-600" />
                <a href="mailto:support@nyumba.co.ke" className="text-gray-600 hover:text-gray-800">
                  support@nyumba.co.ke
                </a>
              </li>
            </ul>
          </div>
        </div>

        <div className="mt-8 flex flex-col items-center justify-between border-t pt-8 sm:flex-row">
          <p className="mb-4 text-sm text-gray-600 sm:mb-0">
            © {new Date().getFullYear()} Nyumba. All rights reserved.
          </p>
          <div className="flex space-x-4 text-sm text-gray-600">
            <Link href="/about" className="hover:text-gray-800">About</Link>
            <Link href="/Pages/contact/" className="hover:text-gray-800">Contact</Link>
            <Link href="/properties" className="hover:text-gray-800">Properties</Link>
          </div>
        </div>
      </div>
    </footer>
  );
}
