import Image from "next/image";
import Link from "next/link";
import Heroimg from "./Public/Image/herohouse.png";
import Homeservice from "./Components/ui/Homeservice";
import { ChevronDown } from "lucide-react";
import "./style/Homeservice.css";
import { Button } from "@/app/Components/ui/Button";

export default function Home() {
  return (
    <div>
      <main>
        <section className="container mx-auto flex flex-col items-center gap-8 px-4 pb-12 pt-24 md:flex-row md:justify-between">
          <div className="flex-1">
            <h1 className="mb-4 text-4xl font-bold leading-tight text-black sm:text-5xl">
              Nyumba: your gateway to trusted property in Kenya.
            </h1>
            <p className="mb-8 text-xl text-gray-600">
              Nyumba is a user-friendly platform for property solutions,
              connecting customers and stakeholders.
            </p>
            <div className="flex flex-wrap gap-4">
              <Button variant="primary" size="lg" asChild>
                <Link href="/properties">Start exploring</Link>
              </Button>
              <Button variant="secondary" size="lg" asChild>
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
        <div className="container mx-auto items-center justify-between px-4 py-12">
          <ChevronDown aria-hidden="true" className="mx-auto mb-8 h-6 w-6 text-black" />
          <div className="grid grid-cols-1 gap-10 md:grid-cols-2 lg:grid-cols-4">
            <StatItem
              title="Your Property Portfolio"
              value="$802,906,041"
              className="text-3xl md:text-4xl font-bold text-black"
            />
            <StatItem
              title="Current Property Value"
              value="7,366%"
              className="text-3xl md:text-4xl font-bold text-black"
            />
            <StatItem
              title="Total Properties Listed"
              value="Over $3 billion"
              className="text-3xl md:text-4xl font-bold text-black"
            />
            <StatItem
              title="% Properties Listed"
              value="90.4%"
              className="text-3xl md:text-4xl font-bold text-black"
            />
          </div>
          <p className="mt-6 text-center text-sm text-gray-500">Illustrative figures.</p>
        </div>
        <Homeservice />
      </main>
    </div>
  );
}

interface StatItemProps {
  title: string;
  value: string;
  className: string;
}

function StatItem({ title, value, className }: StatItemProps) {
  return (
    <div className="space-y-2">
      <h2 className="text-lg font-medium text-black">{title}</h2>
      <p className={className}>{value}</p>
    </div>
  );
}
