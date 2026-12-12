import Image from "next/image";
import Link from "next/link";
import Heroimg from "./Public/Image/herohouse.png";
import Homeservice from "./Components/ui/Homeservice";
import { ChevronDown } from "lucide-react";
import { Button } from "@/app/Components/ui/Button";

export default function Home() {
  return (
    <main>
      <section className="mx-auto flex max-w-content flex-col items-center gap-8 px-4 pb-12 pt-24 md:flex-row md:justify-between">
        <div className="flex-1">
          <h1 className="mb-4 text-4xl font-bold leading-tight text-foreground sm:text-5xl">
            Nyumba: your gateway to trusted property in Kenya.
          </h1>
          <p className="mb-8 text-xl text-muted-foreground">
            Nyumba is a user-friendly platform for property solutions, connecting customers
            and stakeholders.
          </p>
          <div className="flex flex-wrap gap-4">
            <Button size="lg" asChild>
              <Link href="/properties">Start exploring</Link>
            </Button>
            <Button variant="outline" size="lg" asChild>
              <Link href="/provider/listings">List property</Link>
            </Button>
          </div>
        </div>
        <div className="flex-1">
          <Image
            src={Heroimg}
            alt="Colorful house illustration"
            width={400}
            height={400}
            className="h-auto w-full max-w-[400px] object-contain"
          />
        </div>
      </section>

      <section className="mx-auto max-w-content px-4 py-12">
        <ChevronDown aria-hidden="true" className="mx-auto mb-8 h-6 w-6 text-subtle" />
        <div className="grid grid-cols-1 gap-6 sm:grid-cols-2 lg:grid-cols-4">
          <StatItem title="Your Property Portfolio" value="$802,906,041" />
          <StatItem title="Current Property Value" value="7,366%" />
          <StatItem title="Total Properties Listed" value="Over $3 billion" />
          <StatItem title="% Properties Listed" value="90.4%" />
        </div>
        <p className="mt-6 text-center text-sm text-muted-foreground">Illustrative figures.</p>
      </section>

      <section className="mx-auto max-w-content px-4 pb-16">
        <Homeservice />
      </section>
    </main>
  );
}

interface StatItemProps {
  title: string;
  value: string;
}

function StatItem({ title, value }: StatItemProps) {
  return (
    <div className="rounded-card border border-border bg-surface p-6 shadow-card">
      <h2 className="text-sm font-medium text-muted-foreground">{title}</h2>
      <p className="mt-2 text-3xl font-bold text-foreground md:text-4xl">{value}</p>
    </div>
  );
}
