import Link from "next/link";

import Homeservice from "./Components/ui/Homeservice";
import { Button } from "@/app/Components/ui/Button";
import { SectionHeading } from "@/app/Components/ui/SectionHeading";
import { TitleBlock } from "@/app/Components/ui/TitleBlock";
import { SitePlan } from "@/app/Components/property/SitePlan";

export default function Home() {
  return (
    <main>
      <section className="border-b border-border bg-surface">
        <div className="mx-auto grid max-w-content items-center gap-10 px-4 py-14 lg:grid-cols-[1.05fr_0.95fr] lg:gap-16 lg:py-20">
          <div>
            <h1 className="text-balance font-display text-4xl font-bold leading-[1.08] tracking-tight text-foreground sm:text-5xl">
              Every home starts as a plot of land. Know yours before you sign.
            </h1>
            <p className="mt-5 max-w-measure text-lg leading-relaxed text-muted-foreground">
              Nyumba lists homes, apartments and land across Kenya with the details that
              decide a purchase: locality, plot size, price, and the provider on the
              other end.
            </p>
            <div className="mt-8 flex flex-wrap gap-3">
              <Button size="lg" asChild>
                <Link href="/properties">Explore listings</Link>
              </Button>
              <Button variant="outline" size="lg" asChild>
                <Link href="/provider/listings">List a property</Link>
              </Button>
            </div>
          </div>

          <div className="sheet-grid rounded-sheet border border-border bg-surface p-4 sm:p-6">
            <SitePlan />
          </div>
        </div>
      </section>

      <section className="mx-auto max-w-content px-4 py-14">
        <TitleBlock
          columns={4}
          fields={[
            {
              label: "Listings",
              value: "Homes, apartments, land",
            },
            {
              label: "Coverage",
              value: "Kenya, county by county",
            },
            {
              label: "Providers",
              value: "Verified landlords and agents",
            },
            {
              label: "Payment",
              value: "M-Pesa, once an offer is accepted",
            },
          ]}
        />
      </section>

      <section className="mx-auto max-w-content px-4 pb-16">
        <SectionHeading
          reference="Drawing set"
          description="Three ways to move, whether you are buying, renting, or listing."
          className="mb-8"
        >
          Choose a path
        </SectionHeading>
        <Homeservice />
      </section>
    </main>
  );
}
