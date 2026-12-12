import Image, { type StaticImageData } from "next/image";
import Spot1 from "../../Public/Image/spot1.webp";
import Spot2 from "../../Public/Image/spot2.webp";
import Spot3 from "../../Public/Image/spot3.webp";
import { Button } from "./Button";

const images: Record<number, StaticImageData> = {
  1: Spot1,
  2: Spot2,
  3: Spot3,
};

export interface ServiceCardProps {
  title: string;
  description: string;
  buttonText: string;
  onClick: () => void;
  imageNumber: number;
}

export function ServiceCard({
  title,
  description,
  buttonText,
  onClick,
  imageNumber,
}: ServiceCardProps) {
  return (
    <article className="flex h-full flex-col rounded-card border border-border bg-surface p-6 shadow-card">
      <Image
        src={images[imageNumber] ?? Spot1}
        alt=""
        width={120}
        height={120}
        className="h-24 w-24"
      />
      <h2 className="mt-4 text-lg font-semibold text-foreground">{title}</h2>
      <p className="mt-2 flex-1 text-sm leading-relaxed text-muted-foreground">{description}</p>
      <Button variant="link" onClick={onClick} className="mt-4 self-start px-0">
        {buttonText}
      </Button>
    </article>
  );
}
