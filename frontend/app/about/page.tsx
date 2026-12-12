import { Button } from "../Components/ui";
import { SectionHeading } from "../Components/ui/SectionHeading";
import { TitleBlock } from "../Components/ui/TitleBlock";

export default function AboutPage() {
  return (
    <main className="min-h-screen bg-background px-6 pb-16 pt-12">
      <div className="mx-auto max-w-3xl">
        <SectionHeading
          as="h1"
          reference="Sheet 00"
          description="Nyumba helps people across Kenya discover trusted homes and spaces, connect with providers, and move forward with confidence."
        >
          Property decisions deserve more clarity.
        </SectionHeading>

        <div className="mt-8 space-y-5 text-base leading-relaxed text-muted-foreground">
          <p>
            Buying or renting in Kenya usually means reading a listing that tells you
            almost nothing useful. How big is the plot. Which county is it in. Who is
            the landlord. Whether the price is negotiable.
          </p>
          <p>
            Nyumba was built to answer those questions first. Every listing carries
            its locality, size, purpose and price up front, and every provider is
            reviewed before they can publish.
          </p>
          <p>
            When you find a place, you can ask a question, request a viewing, or make
            an offer. If an offer is accepted, you pay by M-Pesa, and the payment is
            only marked complete once the provider confirms it.
          </p>
        </div>

        <TitleBlock
          className="mt-10"
          columns={3}
          fields={[
            { label: "Founded", value: "Nairobi, Kenya" },
            { label: "Coverage", value: "47 counties" },
            { label: "Payments", value: "M-Pesa via Safaricom" },
            { label: "Providers", value: "Landlords and agents" },
            { label: "Seekers", value: "Buyers and tenants" },
            { label: "Languages", value: "English, Kiswahili" },
          ]}
        />

        <div className="mt-10 flex flex-wrap gap-3">
          <Button href="/properties">Explore properties</Button>
          <Button href="/provider/listings" variant="outline">
            List a property
          </Button>
        </div>
      </div>
    </main>
  );
}
