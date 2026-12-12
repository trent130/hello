"use client";

import { useRouter } from "next/navigation";
import { ServiceCard } from "./ServiceCard";

const services = [
  {
    reference: "A-01",
    title: "Buy a home",
    description:
      "Browse homes, apartments and land for sale, with the plot details and price up front.",
    buttonText: "Browse homes",
    href: "/properties?listing_type=sale",
    imageNumber: 1,
  },
  {
    reference: "A-02",
    title: "Rent a home",
    description:
      "Search long-term rentals and request a viewing directly from the provider.",
    buttonText: "Find rentals",
    href: "/properties?listing_type=rent",
    imageNumber: 3,
  },
  {
    reference: "A-03",
    title: "Sell a home",
    description:
      "Apply to list a property, then manage your listings, inquiries and offers in one place.",
    buttonText: "See your options",
    href: "/provider/listings",
    imageNumber: 2,
  },
];

export function Homeservice() {
  const router = useRouter();

  return (
    <div className="grid gap-6 md:grid-cols-2 lg:grid-cols-3">
      {services.map((service) => (
        <ServiceCard
          key={service.reference}
          reference={service.reference}
          title={service.title}
          description={service.description}
          buttonText={service.buttonText}
          onClick={() => router.push(service.href)}
          imageNumber={service.imageNumber}
        />
      ))}
    </div>
  );
}

export default Homeservice;
