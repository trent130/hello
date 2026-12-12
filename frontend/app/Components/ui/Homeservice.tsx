"use client";

import { useRouter } from "next/navigation";
import { ServiceCard } from "./ServiceCard";

const services = [
  {
    title: "Buy a home",
    description:
      "Find your place with an immersive photo experience and the most listings, including things you won’t find anywhere else.",
    buttonText: "Browse homes",
    href: "/properties?listing_type=sale",
    imageNumber: 1,
  },
  {
    title: "Sell a home",
    description:
      "No matter what path you take to sell your home, we can help you navigate a successful sale.",
    buttonText: "See your options",
    href: "/provider/listings",
    imageNumber: 2,
  },
  {
    title: "Rent a home",
    description:
      "We’re creating a seamless online experience - from shopping on the largest rental network, to applying, to paying rent.",
    buttonText: "Find rentals",
    href: "/properties?listing_type=rent",
    imageNumber: 3,
  },
];

export function Homeservice() {
  const router = useRouter();

  return (
    <div className="grid gap-6 md:grid-cols-2 lg:grid-cols-3">
      {services.map((service) => (
        <ServiceCard
          key={service.title}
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
