import Link from "next/link";
import { Card, CardContent, CardHeader, CardTitle } from "../Components/ui/Card";

const links = [
  {
    href: "/saved",
    title: "Saved properties",
    description: "Return to the places you want to revisit.",
  },
  {
    href: "/offers",
    title: "Offers and requests",
    description: "Track offers, reservation requests, and provider responses.",
  },
  {
    href: "/provider/listings",
    title: "Provider workspace",
    description: "Apply to list properties or manage your inventory.",
  },
  {
    href: "/Pages/profile",
    title: "Account profile",
    description: "View your account details, role and provider status.",
  },
];

export default function AccountPage() {
  return (
    <main className="min-h-screen bg-surface-muted px-6 pb-16 pt-32">
      <div className="mx-auto max-w-4xl">
        <p className="text-sm font-semibold uppercase tracking-[0.2em] text-brand">Your account</p>
        <h1 className="mt-3 text-4xl font-bold tracking-tight text-foreground">
          Keep your property journey organized.
        </h1>
        <div className="mt-8 grid gap-5 sm:grid-cols-2">
          {links.map((link) => (
            <Link key={link.href} href={link.href} className="group block">
              <Card className="h-full transition-colors group-hover:border-brand">
                <CardHeader>
                  <CardTitle>{link.title}</CardTitle>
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
