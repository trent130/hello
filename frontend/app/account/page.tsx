import Link from "next/link";

import { Card, CardContent, CardHeader, CardTitle } from "../Components/ui/Card";
import { SectionHeading } from "../Components/ui/SectionHeading";

const links = [
  {
    href: "/saved",
    reference: "C-01",
    title: "Saved properties",
    description: "Return to the places you want to revisit.",
  },
  {
    href: "/offers",
    reference: "C-02",
    title: "Offers and requests",
    description: "Track offers, reservation requests, and provider responses.",
  },
  {
    href: "/provider/listings",
    reference: "C-03",
    title: "Provider workspace",
    description: "Apply to list properties or manage your inventory.",
  },
  {
    href: "/Pages/profile",
    reference: "C-04",
    title: "Account profile",
    description: "View your account details, role and provider status.",
  },
];

export default function AccountPage() {
  return (
    <main className="min-h-screen bg-background px-6 pb-16 pt-12">
      <div className="mx-auto max-w-4xl">
        <SectionHeading
          as="h1"
          reference="Your file"
          description="Everything you are tracking, in one place."
          className="mb-8"
        >
          Keep your property journey organized.
        </SectionHeading>

        <div className="grid gap-5 sm:grid-cols-2">
          {links.map((link) => (
            <Link key={link.href} href={link.href} className="group block rounded-sheet">
              <Card className="h-full transition-colors group-hover:border-brand">
                <CardHeader>
                  <div className="flex items-baseline justify-between gap-3">
                    <CardTitle>{link.title}</CardTitle>
                    <span className="font-mono text-2xs uppercase tracking-stamp text-subtle">
                      {link.reference}
                    </span>
                  </div>
                </CardHeader>
                <CardContent>
                  <p className="text-muted-foreground">{link.description}</p>
                </CardContent>
              </Card>
            </Link>
          ))}
        </div>
      </div>
    </main>
  );
}
